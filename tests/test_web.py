"""الخادم: الدخول، وفصل بوابة المواطن عن بوابة الموظف، من عناوين الصفحات مباشرة كما يفعل أي متصفح."""
import html
import re

import pytest
from fastapi.testclient import TestClient
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from balaghat.accounts import Accounts
from balaghat.store import StorageError
from balaghat.web import create_app

from conftest import PASSWORD, ROOT, add_people, analysis_json

PAGE = {"accept": "text/html"}
NEW = "another-one-2"


@pytest.fixture
def site(make_desk):
    desk, transport = make_desk(analysis_json())
    app = create_app(desk)

    def browser(**headers) -> TestClient:
        return TestClient(app, base_url="http://127.0.0.1:7860", headers=headers, follow_redirects=False)
    return desk, browser


def sign_in(client, portal, email, password=PASSWORD):
    return client.post(f"/{portal}/login", data={"email": email, "password": password})


def test_nothing_opens_without_signing_in(site):
    _, browser = site
    c = browser()
    assert c.get("/").headers["location"] == "/citizen/"
    for portal in ("citizen", "staff"):
        for path in ("", "/", "/app/ar/", "/app/en/", "/password", "/anything"):
            r = c.get(f"/{portal}{path}", headers=PAGE)
            assert (r.status_code, r.headers.get("location")) == (303, f"/{portal}/login"), path
        for path in ("config", "gradio_api/info", "gradio_api/startup-events", "gradio_api/file=/etc/hosts", "theme.css"):
            assert c.get(f"/{portal}/app/ar/{path}").status_code == 401
        assert c.post(f"/{portal}/app/ar/gradio_api/queue/join", json={}).status_code == 401
    for path in ("/docs", "/openapi.json", "/redoc"):
        assert c.get(path).status_code == 404


def test_citizen_session_never_opens_the_staff_portal(site):
    desk, browser = site
    people = add_people(desk.store)
    c = browser()
    r = sign_in(c, "citizen", "citizen@example.test")
    assert (r.status_code, r.headers["location"]) == (303, "/citizen/app/ar/")
    cookie = next(x for x in r.headers.get_list("set-cookie") if x.startswith("blg_citizen="))
    assert "HttpOnly" in cookie and "SameSite=lax" in cookie and "Path=/citizen" in cookie
    assert c.get("/citizen/app/ar/", headers=PAGE).status_code == 200
    token = re.match(r"blg_citizen=([^;]+)", cookie)[1]
    forged = browser(cookie=f"blg_staff={token}; blg_citizen={token}")                # رمز المواطن مكان رمز الموظف
    for path in ("/staff/app/ar/", "/staff/app/ar/config", "/staff/"):
        assert forged.get(path).status_code == 401 and c.get(path, headers=PAGE).headers["location"] == "/staff/login"
    assert sign_in(browser(), "staff", "citizen@example.test").status_code == 401
    staff_token = Accounts(desk.store).open_session(people["admin"])
    assert browser(cookie=f"blg_citizen={staff_token}").get("/citizen/app/ar/config").status_code == 401


def call(client, base: str, desk_fn: str, data: list):
    """يستدعي دالة من دوال الصفحة كما يستدعيها المتصفح."""
    config = client.get(f"{base}config").json()
    fn = next(d for d in config["dependencies"] if d["api_name"] == desk_fn)
    joined = client.post(f"{base}gradio_api/queue/join", json={"data": data, "fn_index": fn["id"], "session_hash": "t1"})
    assert joined.status_code == 200, joined.text
    with client.stream("GET", f"{base}gradio_api/queue/data", params={"session_hash": "t1"}) as r:
        for line in r.iter_lines():
            if "process_completed" in line:
                return line
    raise AssertionError("no answer")


def test_the_server_decides_who_is_asking(site):
    desk, browser = site
    people = add_people(desk.store)
    for who in ("citizen", "other"):
        desk.submit(f"report of {who}", source="form", citizen_id=people[who].id)
    with browser() as c:
        sign_in(c, "citizen", "citizen@example.test")
        answer = call(c, "/citizen/app/ar/", "my_cases", [])
        assert "report of citizen" in answer and "report of other" not in answer
    with browser() as c:
        sign_in(c, "staff", "employee@example.test")
        assert "report of other" in call(c, "/staff/app/en/", "board", ["", "", "", "", None, None])


def test_registration_sign_out_and_language(site):
    desk, browser = site
    c = browser()
    assert 'lang="en" dir="ltr"' in c.get("/citizen/register?lang=en").text
    form = {"name": "Sara", "email": "sara@example.test", "password": PASSWORD, "again": PASSWORD}
    r = c.post("/citizen/register", data={**form, "again": "different-1"})
    assert r.status_code == 400 and "do not match" in r.text and PASSWORD not in r.text and 'value="sara@example.test"' in r.text
    r = c.post("/citizen/register", data=form)
    assert r.headers["location"] == "/citizen/app/en/" and desk.store.users()[0].role == "citizen"
    assert c.get("/citizen/login").headers["location"] == "/citizen/app/en/"
    old = c.cookies["blg_citizen"]
    assert c.get("/citizen/logout").headers["location"] == "/citizen/login"
    assert c.get("/citizen/app/en/config").status_code == 401 and browser(cookie=f"blg_citizen={old}").get("/citizen/app/en/config").status_code == 401


def test_first_admin_link(site):
    desk, browser = site
    code = desk.accounts.setup_code
    c = browser()
    page = c.get(f"/staff/setup?code={code}").text
    assert f'value="{code}"' in page and f"code={code}&lang=en" in html.unescape(page)
    form = {"name": "Mona", "email": "m@example.test", "password": PASSWORD, "again": PASSWORD}
    assert c.post("/staff/setup", data={**form, "code": "guess"}).status_code == 400 and not desk.store.has_admin()
    assert c.post("/staff/setup", data={**form, "code": code}).headers["location"] == "/staff/app/ar/"
    assert c.get("/staff/app/ar/", headers=PAGE).status_code == 200
    assert browser().get(f"/staff/setup?code={code}").headers["location"] == "/staff/login"
    assert browser().post("/staff/setup", data={**form, "email": "e@example.test", "code": code}).status_code == 400 and len(desk.store.users()) == 1


def test_temporary_password_must_be_changed_first(site):
    desk, browser = site
    admin = add_people(desk.store)["admin"]
    _, temporary = desk.accounts.add_staff(admin.id, name="New", email="n@example.test", role="employee")
    c = browser()
    sign_in(c, "staff", "n@example.test", temporary)
    assert c.get("/staff/app/ar/", headers=PAGE).headers["location"] == "/staff/password" and c.get("/staff/app/ar/config").status_code == 403
    assert c.post("/staff/password", data={"current": "wrong", "password": NEW, "again": NEW}).status_code == 400
    assert c.post("/staff/password", data={"current": temporary, "password": NEW, "again": NEW}).headers["location"] == "/staff/app/ar/"
    assert c.get("/staff/app/ar/", headers=PAGE).status_code == 200


def test_suspended_employee_is_out_at_once(site):
    desk, browser = site
    people = add_people(desk.store)
    c = browser()
    sign_in(c, "staff", "employee@example.test")
    assert c.get("/staff/app/ar/config").status_code == 200
    desk.accounts.set_active(people["admin"].id, people["employee"].id, False)
    assert c.get("/staff/app/ar/config").status_code == 401 and "موقوف" in sign_in(c, "staff", "employee@example.test").text


def test_other_sites_cannot_send_requests(site):
    desk, browser = site
    add_people(desk.store)
    for headers in ({"origin": "https://evil.example"}, {"origin": "null"}, {"sec-fetch-site": "cross-site"}):
        assert browser(**headers).post("/citizen/login", data={"email": "citizen@example.test", "password": PASSWORD}).status_code == 403
    assert browser(origin="http://127.0.0.1:7860").post("/citizen/login", data={"email": "citizen@example.test", "password": PASSWORD}).status_code == 303


def test_page_source_hides_the_inside(site):
    desk, browser = site
    add_people(desk.store)
    c = browser()
    sign_in(c, "citizen", "citizen@example.test")
    r = c.get("/citizen/app/ar/", headers={**PAGE, "accept-encoding": "br, gzip"})
    assert r.headers["x-content-type-options"] == "nosniff" and r.text.index("blg_ui") < r.text.index("gradio_config")       # المظهر يُطبق قبل تشغيل الصفحة
    for word in ("Gemini", "gemini", "Supabase", "تحليل", "المخرجات", "confidence", "الثقة"):
        assert word not in r.text, word


def test_signed_in_citizen_cannot_read_project_files(site):
    desk, browser = site
    add_people(desk.store)
    c = browser()
    sign_in(c, "citizen", "citizen@example.test")
    for path in (ROOT / ".env", ROOT / "app.py", desk.storage / "complaints.db", "/etc/hosts", "app.py"):
        assert c.get(f"/citizen/app/ar/gradio_api/file={path}").status_code in (403, 404), path


def test_typed_values_are_escaped_and_storage_errors_are_calm(site, monkeypatch):
    desk, browser = site
    c = browser()
    r = sign_in(c, "citizen", '"><script>alert(1)</script>')
    assert r.status_code == 401 and "<script>alert" not in r.text

    def broken(*a, **k):
        raise StorageError("Supabase is down")
    monkeypatch.setattr(desk.store, "session_user", broken)
    monkeypatch.setattr(desk.store, "user_by_email", broken)
    for r in (c.get("/citizen/app/ar/", headers={**PAGE, "cookie": "blg_citizen=x"}), sign_in(c, "citizen", "a@example.test")):
        assert r.status_code == 503 and "الخدمة غير متاحة الآن" in r.text and "Supabase" not in r.text


def test_hosted_app_behind_https_proxy(make_desk):
    """كما يعمل على الاستضافة: الزائر يدخل عبر https، والطلب يصل إلى التطبيق عبر http من خادم الاستضافة."""
    desk, _ = make_desk(analysis_json())
    add_people(desk.store)
    app = ProxyHeadersMiddleware(create_app(desk, public=True), trusted_hosts="*")

    def visitor(ip, forged="9.9.9.9"):
        return TestClient(app, base_url="http://blg.example.test", follow_redirects=False,
                          headers={**PAGE, "x-forwarded-proto": "https", "x-forwarded-for": f"{forged}, {ip}", "cf-connecting-ip": ip, "origin": "https://blg.example.test"})
    c = visitor("1.1.1.1")
    assert c.get("/healthz").json() == {"ok": True}
    r = sign_in(c, "citizen", "citizen@example.test")
    assert r.status_code == 303 and all("secure" in x.lower() for x in r.headers.get_list("set-cookie"))
    assert r.headers["strict-transport-security"] and r.headers["x-robots-tag"] == "noindex, nofollow"
    token = re.search(r"blg_citizen=([^;]+)", r.headers["set-cookie"])[1]
    page = c.get("/citizen/app/ar/", headers={"cookie": f"blg_citizen={token}"})
    assert page.status_code == 200 and "https://blg.example.test/citizen/app/ar" in page.text and "http://blg.example.test" not in page.text
    # حد المحاولات يتبع عنوان الزائر الحقيقي، ولو زوّر X-Forwarded-For في كل مرة
    for i in range(30):
        sign_in(visitor("2.2.2.2", forged=f"5.5.5.{i}"), "citizen", f"nobody{i}@example.test")
    assert "محاولات كثيرة" in sign_in(visitor("2.2.2.2"), "citizen", "someone@example.test").text
    assert "محاولات كثيرة" not in sign_in(visitor("3.3.3.3"), "citizen", "someone@example.test").text


def test_local_app_ignores_visitor_address_headers(site):
    _, browser = site
    r = browser(**PAGE).get("/citizen/login")
    assert "strict-transport-security" not in r.headers and "x-robots-tag" not in r.headers
