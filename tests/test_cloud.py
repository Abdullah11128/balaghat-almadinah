"""الحفظ في Supabase. لا يتصل أي اختبار هنا بمشروعك الحقيقي، حتى لو كان ملف .env معبّأ.

اختبارات Postgres تعمل فقط إذا ضُبط BALAGHAT_TEST_PG على خادم محلي، وتنشئ قاعدة مؤقتة ثم تحذفها.
"""
import threading
from datetime import datetime

import httpx
import psycopg
import pytest

from balaghat import cloud
from balaghat.cloud import BUCKET, PostgresStore, SupabaseImages
from balaghat.engine import failed_analysis_decision
from balaghat.settings import SupabaseConfig
from balaghat.store import StorageError
from balaghat.ui.citizen import CitizenHandlers
from balaghat.ui.staff import StaffHandlers
from balaghat.workflow import ComplaintDesk

from conftest import add_people, analysis_json, as_user, image_findings

SECRET, PASSWORD = "sb_secret_" + "test_only", "p@ss:w/rd#[1]"
NAMES = ("SUPABASE_URL", "SUPABASE_DB_URL", "SUPABASE_DB_PASSWORD", "SUPABASE_SECRET_KEY")
FULL = ("https://ref.supabase.co", "postgresql://postgres:[YOUR-PASSWORD]@db.ref.supabase.co:5432/postgres", PASSWORD, SECRET)


# ------------------------------------------------------------------ ملف .env
def set_env(monkeypatch, *values):
    for name, value in zip(NAMES, values):
        monkeypatch.setenv(name, value)


def test_no_secrets_means_local_saving(monkeypatch):
    set_env(monkeypatch, FULL[0], FULL[1], "", "")
    assert SupabaseConfig.from_env() is None


def test_complete_values_are_read_and_never_shown(monkeypatch):
    set_env(monkeypatch, *FULL)
    c = SupabaseConfig.from_env()
    assert (c.db_password, c.secret_key) == (PASSWORD, SECRET) and "YOUR-PASSWORD" not in c.db_url
    assert PASSWORD not in repr(c) and SECRET not in repr(c)
    assert PostgresStore(c.db_url, c.db_password)._options["password"] == PASSWORD


def test_password_inside_the_link_is_enough(monkeypatch):
    set_env(monkeypatch, FULL[0], "postgresql://postgres:abc123@db.ref.supabase.co:5432/postgres", "", SECRET)
    c = SupabaseConfig.from_env()
    options = PostgresStore(c.db_url, c.db_password)._options
    assert options["password"] == "abc123" and options["sslmode"] == "require"


@pytest.mark.parametrize("values, expected", [
    ((FULL[0], FULL[1], PASSWORD, ""), "SUPABASE_SECRET_KEY"),
    ((FULL[0], FULL[1], "", SECRET), "SUPABASE_DB_PASSWORD"),
    (("", "", PASSWORD, SECRET), "SUPABASE_URL، SUPABASE_DB_URL"),
    ((*FULL[:3], "sb_publishable_x"), "sb_secret_"),
    (("ref.supabase.co", *FULL[1:]), "https://"),
])
def test_incomplete_or_wrong_values_are_an_error_not_a_silent_fallback(monkeypatch, values, expected):
    set_env(monkeypatch, *values)
    with pytest.raises(StorageError) as e:
        ComplaintDesk.from_env()
    assert expected in e.value.message_ar() and PASSWORD not in e.value.message_ar()


def test_bad_link_error_does_not_leak_the_password():
    with pytest.raises(StorageError) as e:
        PostgresStore("postgresql://postgres:hunter2@host:notaport:1/x y=%zz")
    assert "hunter2" not in str(e.value) and e.value.__cause__ is None and e.value.__suppress_context__


def test_unreachable_database_gives_a_clear_message():
    with pytest.raises(StorageError) as e:
        PostgresStore("postgresql://postgres@127.0.0.1:1/postgres", "x").check()
    assert "تعذّر الوصول إلى Supabase" in e.value.message_ar()


# ------------------------------------------------------------------ الصور
class FakeStorage:
    def __init__(self):
        self.files, self.public, self.status = {}, False, 0

    def __call__(self, request: httpx.Request) -> httpx.Response:
        assert request.headers["apikey"] == SECRET and "authorization" not in request.headers
        if self.status:
            return httpx.Response(self.status, json={"message": "Invalid API key"})
        path = request.url.path.removeprefix("/storage/v1")
        if path == f"/bucket/{BUCKET}":
            return httpx.Response(200, json={"id": BUCKET, "public": self.public})
        name = path.removeprefix(f"/object/{BUCKET}/")
        if request.method == "POST":
            assert request.headers["content-type"] == "image/jpeg"
            self.files[name] = request.read()
            return httpx.Response(200, json={"Key": name})
        if name not in self.files:
            return httpx.Response(400, json={"statusCode": "404", "error": "not_found", "message": "Object not found"})
        return httpx.Response(200, content=self.files[name] if request.method == "GET" else (self.files.pop(name) and b"{}"))


@pytest.fixture
def images():
    fake = FakeStorage()
    return SupabaseImages(FULL[0], SECRET, transport=httpx.MockTransport(fake)), fake


def test_images_round_trip(images):
    store, fake = images
    name = store.save(b"jpeg")
    assert store.load(name) == b"jpeg" and store.load("missing.jpg") is None and store.load("") is None
    store.delete(name)
    assert store.load(name) is None and fake.files == {}


def test_public_bucket_and_wrong_key_are_refused(images):
    store, fake = images
    store.check()
    fake.public = True
    with pytest.raises(StorageError, match="مفتوحة للعامة"):
        store.check()
    fake.status = 401
    with pytest.raises(StorageError, match="المفتاح السري"):
        store.save(b"x")


# ------------------------------------------------------------------ انقطاع الشبكة أثناء الاستخدام
WITH_PHOTO = analysis_json(image=image_findings(), text_image_consistency="consistent")


def broken(*args, **kw):
    raise StorageError(*cloud.UNREACHABLE)


def test_saved_complaint_is_not_reported_as_failed(make_desk, monkeypatch):
    desk, _ = make_desk(analysis_json())
    monkeypatch.setattr(desk.store, "all", broken)
    s = desk.submit("حفرة في الشارع", source="form", district="العليا")
    assert desk.store.get(s.complaint.id) and s.links == []


def test_interface_explains_the_outage(make_desk, monkeypatch, photo_bytes, tmp_path):
    desk, _ = make_desk(WITH_PHOTO, analysis_json())
    people = add_people(desk.store)
    citizen, h = CitizenHandlers(desk), StaffHandlers(desk)
    me = as_user(people["citizen"])
    photo = tmp_path / "p.jpg"
    photo.write_bytes(photo_bytes())
    list(citizen.form_submit("حفرة في الشارع", "العليا", "", str(photo), me))
    cid = desk.store.all()[0].id
    with monkeypatch.context() as m:
        m.setattr(desk.images, "load", broken)
        html, department, *_ = h.complaint(cid)
        assert "تعذّر تحميل صورة البلاغ" in html and department == "الطرق والحفريات"
    for name in ("all", "get", "add", "delete_dataset_sample"):
        monkeypatch.setattr(desk.store, name, broken)
    for message in (h.board("", None, None, None, None, None)[0], h.complaint(cid)[0], h.delete_sample()):
        assert "تعذّر الوصول إلى Supabase" in message
    last = list(citizen.form_submit("بلاغ ثان", "", "", None, me))[-1]
    assert "تعذّر إرسال البلاغ الآن" in last[0] and "Supabase" not in last[0]          # المواطن لا يرى اسم أي خدمة
    assert h.complaint(cid)[1:] == (None, None, None) and all(isinstance(x, dict) for x in last[1:])     # النموذج يبقى كما كتبه المواطن


# ------------------------------------------------------------------ العمليات نفسها على SQLite وPostgres
@pytest.fixture
def decision():
    from balaghat.engine import EnginePolicy
    return failed_analysis_decision(EnginePolicy(0.85, True), "نص", "خطأ").to_dict()


AUTO = {"route": "auto", "urgency": "non_urgent", "priority": "normal"}


def test_complaint_life_cycle(store, decision):
    at = datetime(2026, 3, 1, 23, 59, 5)
    c = store.add(text="حفرة '؟' 100% \x00 😡", source="chat", decision={**decision, **AUTO}, analysis=analysis_json(), quality={"score": 80},
                  examples=[{"text": "مثال"}], model="m", district="العليا", conversation="كلام المواطن", created_at=at)
    assert c.id == "BLG-260301-001" and c.created_at == at and c.status == "auto_routed" and c == store.get(c.id)
    assert c.analysis == analysis_json() and c.examples == [{"text": "مثال"}] and c.text.startswith("حفرة '؟' 100%") and "😡" in c.text
    failed = store.add(text="ب", source="form", decision=decision, error="تعذّر", created_at=at)
    assert failed.id.endswith("-002") and failed.status == "pending_analysis" and failed.analysis is None and failed.quality is None and failed.examples == []
    assert [x.id for x in store.all()] == [failed.id, c.id]

    n = store.employee_update(c.id, department="الإنارة", urgency="non_urgent", status="closed", note="ملاحظة")
    assert (n.final_department, n.employee_urgency, n.status, n.department) == ("الإنارة", "", "closed", c.department)
    again = store.set_analysis(c.id, decision=decision, analysis=analysis_json(), quality=None, examples=[], model="m2")
    assert again.status == "closed" and again.ai_model == "m2"
    log = store.events(c.id)
    assert [e["action"] for e in log] == ["submitted", "conversation", "status", "employee_update", "reanalyzed"]
    assert all(abs((datetime.now() - datetime.fromisoformat(e["at"])).total_seconds()) < 60 and len(e["at"]) == 19 for e in log)

    store.add_followup(c.id, "a.jpg", {"status": "not_resolved"})
    f, = store.followups(c.id)
    assert f["comparison"] == {"status": "not_resolved"} and f["image_path"] == "a.jpg" and isinstance(f["at"], str)
    store.review_link(failed.id, c.id, "duplicate", "confirmed")
    store.review_link(c.id, failed.id, "duplicate", "dismissed")
    assert store.link_reviews() == {(c.id, failed.id, "duplicate"): "dismissed"}
    for call in (lambda: store.employee_update("لا", department="", urgency="urgent", status="closed"),
                 lambda: store.set_analysis("لا", decision=decision, analysis=None, quality=None, examples=[], model="")):
        with pytest.raises(KeyError):
            call()
    assert store.get("لا") is None


def test_deleting_the_sample_keeps_citizen_complaints(store, decision):
    mine = store.add(text="مواطن", source="form", decision=decision)
    sample = [store.add(text=f"عينة {i}", source="dataset", source_ref=f"R{i}", decision=decision) for i in range(3)]
    store.review_link(mine.id, sample[0].id, "duplicate", "confirmed")
    store.review_link(sample[1].id, sample[0].id, "correlation", "confirmed")
    store.add_followup(sample[0].id, "a.jpg", {"status": "x"})
    assert store.dataset_refs() == {"R0", "R1", "R2"} and store.delete_dataset_sample() == 3
    assert [c.id for c in store.all()] == [mine.id] and store.link_reviews() == {} and store.followups(sample[0].id) == []
    assert store.events(sample[0].id) == [] and store.events(mine.id) and store.dataset_refs() == set()


def test_simultaneous_submissions_get_different_numbers(store, decision):
    got, errors = [], []

    def send(i):
        try:
            got.append(store.add(text=str(i), source="form", decision=decision).id)
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)
    threads = [threading.Thread(target=send, args=(i,)) for i in range(12)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert not errors and len(set(got)) == 12 == len(store.all())


# ------------------------------------------------------------------ خاص بـ Postgres
def test_public_roles_cannot_touch_the_tables(pg_url):
    with psycopg.connect(pg_url, autocommit=True) as db:
        tables = [r[0] for r in db.execute("SELECT relname FROM pg_class WHERE relkind='r' AND relnamespace='public'::regnamespace AND relrowsecurity")]
        assert sorted(tables) == ["complaints", "events", "followups", "link_reviews", "notifications", "sessions", "users"]
        for role in ("anon", "authenticated"):
            db.execute(f"SET ROLE {role}")
            for sql in ("SELECT * FROM {}", "DELETE FROM {}", "TRUNCATE {} CASCADE"):
                for table in tables:
                    with pytest.raises(psycopg.errors.InsufficientPrivilege):
                        db.execute(sql.format(table))
            db.execute("RESET ROLE")


def test_lost_connection_is_replaced_and_failed_write_leaves_nothing(pg_url, decision, monkeypatch):
    s = PostgresStore(psycopg.conninfo.make_conninfo(pg_url, sslmode="disable"))
    s.check()
    s.check_write()
    assert s.all() == []
    with psycopg.connect(pg_url, autocommit=True) as admin:
        admin.execute("SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE application_name='balaghat' AND datname=current_database()")
    monkeypatch.setattr(cloud, "_CHECK_AFTER_S", -1)
    c = s.add(text="بعد الانقطاع", source="form", decision=decision)
    with pytest.raises(StorageError, match="رفضت قاعدة البيانات"):
        s.employee_update(c.id, department="x", urgency="urgent", status="حالة غير معروفة")
    assert s.get(c.id) == c and len(s.events(c.id)) == 1
    with pytest.raises(KeyError):
        s.review_link(c.id, "BLG-000000-999", "duplicate", "confirmed")


def test_missing_tables_message(pg_url):
    with psycopg.connect(pg_url, autocommit=True) as db:
        db.execute("ALTER TABLE complaints DROP COLUMN citizen_id")          # قاعدة لم تُنفذ فيها آخر ترقية
    with pytest.raises(StorageError, match="جداول التطبيق ناقصة"):
        PostgresStore(psycopg.conninfo.make_conninfo(pg_url, sslmode="disable")).check()


def test_whole_desk_on_postgres(pg_url, make_service, images, photo_bytes, tmp_path):
    from balaghat.ai.images import prepare_image
    service, _ = make_service(WITH_PHOTO, analysis_json(), WITH_PHOTO)
    db = PostgresStore(psycopg.conninfo.make_conninfo(pg_url, sslmode="disable"))
    desk = ComplaintDesk(config=service.client.config, storage=tmp_path / "s", service=service, policy_path=tmp_path / "no.json",
                         store=db, images=images[0])
    a = desk.submit("حفرة كبيرة في شارع العليا", source="form", district="العليا", image=prepare_image(photo_bytes()))
    b = desk.submit("حفرة كبيرة في شارع العليا", source="form", district="العليا")
    assert [x.kind for x in b.links] == ["duplicate"] and a.complaint.image_path in images[1].files
    h, admin = StaffHandlers(desk), as_user(add_people(db)["admin"])
    assert "في Supabase" in h.status(admin) and "data:image/jpeg" in h.complaint(a.complaint.id)[0]
    assert a.complaint.id in h.board("", None, None, None, None, None)[1] and not (tmp_path / "s" / "complaints.db").exists()
    assert desk.reanalyze(a.complaint.id).status == a.complaint.status
