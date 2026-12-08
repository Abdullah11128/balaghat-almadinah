"""خادم التطبيق: صفحات الدخول، وبوابة المواطن، وبوابة الموظف.

كل بوابة تطبيق Gradio مستقل خلف حارس يفحص الجلسة على الخادم. فلا يصل مواطن إلى أي دالة من دوال الموظف، لا من الصفحة ولا من عنوانها المباشر.
"""
from __future__ import annotations

import logging
from urllib.parse import urlsplit

import gradio as gr
from fastapi import FastAPI, Form, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from starlette.datastructures import MutableHeaders

from .accounts import CITIZEN, COOKIE, SESSION_LENGTH, STAFF, AccountError, Accounts, Preferences
from .store import StorageError, User
from .ui import pages, theme
from .ui.citizen import build_citizen
from .ui.staff import build_staff
from .workflow import ComplaintDesk

log = logging.getLogger("balaghat.web")

LANGUAGES = ("ar", "en")
OPEN_PAGES = ("login", "register", "setup")
BUSY = ("الخدمة غير متاحة الآن", "حاول بعد قليل.")


def _portal(path: str) -> tuple[str, str]:
    """اسم البوابة والجزء الذي يليه: ‎/staff/app/ar‎ تعطي staff وapp."""
    first, second = (path.strip("/").split("/") + ["", ""])[:2]
    return (first if first in COOKIE else ""), second


def _lang(request: Request) -> str:
    asked = request.query_params.get("lang") or request.cookies.get("blg_lang") or "ar"
    return asked if asked in LANGUAGES else "ar"


def _same_site(request: Request) -> bool:
    """يمنع موقعًا آخر من إرسال طلب باسم مستخدم داخل."""
    origin = request.headers.get("origin")
    if origin:
        return urlsplit(origin).netloc == request.headers.get("host")
    return request.headers.get("sec-fetch-site", "same-origin") in ("same-origin", "none")


class Guard:
    """يفحص كل طلب قبل أن يصل إلى أي بوابة."""

    def __init__(self, app, accounts: Accounts, heads: dict[str, bytes], public: bool = False):
        """`heads` ما يُضاف إلى رأس صفحة كل بوابة. يضيفه Gradio بعد تشغيل الصفحة، فيتأخر المظهر الداكن وتظهر أزراره بلغة المتصفح."""
        self.app, self.accounts, self.heads, self.public = app, accounts, heads, public

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await (self.app(scope, receive, send) if scope["type"] == "lifespan" else send({"type": "websocket.close"}))
            return
        request = Request(scope)
        portal, page = _portal(request.url.path)
        refused = await self._refuse(request, portal, page)
        extra = self.heads.get(request.url.path.rstrip("/")) if request.method == "GET" else None
        if extra:                # نضيف إلى الصفحة قبل إرسالها، فنطلبها غير مضغوطة
            scope["headers"] = [(k, v) for k, v in scope["headers"] if k != b"accept-encoding"]
        held, body = [], []

        async def send_safe(message):
            if held:
                body.append(message.get("body", b""))
                if message.get("more_body"):
                    return
                page_html = b"".join(body).replace(b"<head>", b"<head>" + extra, 1)
                MutableHeaders(scope=held[0])["content-length"] = str(len(page_html))
                await send(held[0])
                message = {"type": "http.response.body", "body": page_html}
            elif message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers.setdefault("X-Content-Type-Options", "nosniff")
                headers.setdefault("Referrer-Policy", "same-origin")
                headers.setdefault("X-Frame-Options", "SAMEORIGIN")
                if self.public:
                    headers["Strict-Transport-Security"] = "max-age=31536000"
                    headers["X-Robots-Tag"] = "noindex, nofollow"        # مشروع تعليمي، فلا يظهر في البحث كأنه خدمة رسمية
                if portal and page != "app":
                    headers["Cache-Control"] = "no-store"
                if extra and headers.get("content-type", "").startswith("text/html") and not refused:
                    held.append(message)
                    return
            await send(message)
        await (refused or self.app)(scope, receive, send_safe)

    async def _refuse(self, request: Request, portal: str, page: str):
        """رد الرفض أو التحويل، أو None إذا كان الطلب مسموحًا."""
        if request.method not in ("GET", "HEAD", "OPTIONS") and not _same_site(request):
            return JSONResponse({"detail": "cross-site request refused"}, status_code=403)
        if not portal or page in OPEN_PAGES:
            return None
        wants_page = "text/html" in request.headers.get("accept", "")
        try:
            user = await run_in_threadpool(self.accounts.session, portal, request.cookies.get(COOKIE[portal]))
        except StorageError as exc:
            log.warning("session check failed: %s", exc)
            return HTMLResponse(pages.closed(_lang(request), portal, *BUSY), status_code=503) if wants_page else JSONResponse({"detail": "unavailable"}, status_code=503)
        if user is None:
            return RedirectResponse(f"/{portal}/login", status_code=303) if wants_page else JSONResponse({"detail": "sign in first"}, status_code=401)
        if user.must_change_password and page not in ("password", "logout"):
            return RedirectResponse(f"/{portal}/password", status_code=303) if wants_page else JSONResponse({"detail": "change password first"}, status_code=403)
        request.state.user = user
        return None


def create_app(desk: ComplaintDesk, public: bool = False) -> FastAPI:
    accounts = desk.accounts
    app = FastAPI(title="balaghat", docs_url=None, redoc_url=None, openapi_url=None)

    # ------------------------------------------------------------------ أدوات
    def home(user: User) -> str:
        return f"/{STAFF if user.is_staff else CITIZEN}/app/{Preferences.of(user).language}/"

    def enter(request: Request, user: User, to: str = "") -> RedirectResponse:
        portal, p = STAFF if user.is_staff else CITIZEN, Preferences.of(user)
        out = RedirectResponse(to or home(user), status_code=303)
        safe = {"path": f"/{portal}", "samesite": "lax", "secure": request.url.scheme == "https"}
        out.set_cookie(COOKIE[portal], accounts.open_session(user), max_age=int(SESSION_LENGTH[portal].total_seconds()), httponly=True, **safe)
        out.set_cookie("blg_ui", f"{p.theme}.{p.font}", max_age=31_536_000, **safe)       # يقرؤه المتصفح، وليس فيه إلا المظهر
        out.set_cookie("blg_lang", p.language, max_age=31_536_000, **safe)
        return out

    def show(request: Request, page: str, status: int = 200) -> HTMLResponse:
        out = HTMLResponse(page, status_code=status)
        portal, _ = _portal(request.url.path)
        if request.query_params.get("lang") in LANGUAGES:
            out.set_cookie("blg_lang", request.query_params["lang"], max_age=31_536_000, path=f"/{portal}", samesite="lax")
        return out

    def client(request: Request) -> str:
        """عنوان الزائر، لحد المحاولات. ‎X-Forwarded-For‎ يستطيع الزائر تزويره، أما هذا الترويس فتكتبه شبكة الاستضافة نفسها."""
        real = request.headers.get("cf-connecting-ip") if public else None
        return real or (request.client.host if request.client else "")

    def same(password: str, again: str) -> str:
        if password != again:
            raise AccountError("كلمتا المرور غير متطابقتين.")
        return password

    @app.exception_handler(StorageError)
    def storage_failed(request: Request, exc: StorageError):
        log.warning("storage error on %s: %s", request.url.path, exc)
        return HTMLResponse(pages.closed(_lang(request), _portal(request.url.path)[0] or CITIZEN, *BUSY), status_code=503)

    # ------------------------------------------------------------------ الصفحات
    @app.get("/healthz")
    def health():
        return {"ok": True}

    @app.get("/")
    def root():
        return RedirectResponse(f"/{CITIZEN}/", status_code=303)

    def portal_routes(portal: str) -> None:
        @app.get(f"/{portal}")
        @app.get(f"/{portal}/")
        def start(request: Request):
            return RedirectResponse(home(request.state.user), status_code=303)

        @app.get(f"/{portal}/login")
        def login_page(request: Request):
            user = accounts.session(portal, request.cookies.get(COOKIE[portal]))
            return RedirectResponse(home(user), status_code=303) if user else show(request, pages.login(_lang(request), portal))

        @app.post(f"/{portal}/login")
        def login(request: Request, email: str = Form(""), password: str = Form("")):
            try:
                user = accounts.sign_in(portal, email, password, client(request))
            except AccountError as exc:
                return show(request, pages.login(_lang(request), portal, email=email, error=str(exc)), 401)
            return enter(request, user)

        @app.get(f"/{portal}/password")
        def password_page(request: Request):
            return show(request, pages.password(_lang(request), portal))

        @app.post(f"/{portal}/password")
        def password(request: Request, current: str = Form(""), password: str = Form(""), again: str = Form("")):
            try:
                accounts.change_password(request.state.user.id, current, same(password, again), keep_token=request.cookies.get(COOKIE[portal]))
            except AccountError as exc:
                return show(request, pages.password(_lang(request), portal, error=str(exc)), 400)
            return RedirectResponse(home(request.state.user), status_code=303)

        @app.get(f"/{portal}/logout")
        def logout(request: Request):
            accounts.sign_out(request.cookies.get(COOKIE[portal]))
            out = RedirectResponse(f"/{portal}/login", status_code=303)
            out.delete_cookie(COOKIE[portal], path=f"/{portal}")
            return out

    portal_routes(CITIZEN)
    portal_routes(STAFF)

    @app.get("/citizen/register")
    def register_page(request: Request):
        return show(request, pages.register(_lang(request)))

    @app.post("/citizen/register")
    def register(request: Request, name: str = Form(""), email: str = Form(""), password: str = Form(""), again: str = Form("")):
        try:
            user = accounts.register_citizen(name=name, email=email, password=same(password, again), client=client(request), language=_lang(request))
        except AccountError as exc:
            return show(request, pages.register(_lang(request), name=name, email=email, error=str(exc)), 400)
        return enter(request, user)

    @app.get("/staff/setup")
    def setup_page(request: Request, code: str = ""):
        if not accounts.setup_code:
            return RedirectResponse("/staff/login", status_code=303)
        return show(request, pages.setup(_lang(request), code))

    @app.post("/staff/setup")
    def setup(request: Request, code: str = Form(""), name: str = Form(""), email: str = Form(""), password: str = Form(""), again: str = Form("")):
        try:
            user = accounts.create_first_admin(code, name=name, email=email, password=same(password, again), language=_lang(request))
        except AccountError as exc:
            return show(request, pages.setup(_lang(request), code, name=name, email=email, error=str(exc)), 400)
        return enter(request, user)

    # ------------------------------------------------------------------ البوابتان
    def who(portal: str):
        """رقم الحساب الذي تراه دوال Gradio في request.username."""
        def current(request: Request) -> str | None:
            user = accounts.session(portal, request.cookies.get(COOKIE[portal]))
            return user.id if user else None
        return current

    heads = {}
    for portal, build in ((CITIZEN, build_citizen), (STAFF, build_staff)):
        for lang in LANGUAGES:
            path, blocks = f"/{portal}/app/{lang}", build(desk, lang)
            for fn in blocks.fns.values():
                fn.api_visibility = "private"            # لا تُنشر للمتصفح أسماء الدوال وشروحها
            app = gr.mount_gradio_app(app, blocks, path=path, auth_dependency=who(portal), footer_links=[], ssr_mode=False, max_file_size="15mb",
                                      show_error=False, css=theme.app_css(lang), theme=gr.themes.Default(primary_hue="blue", secondary_hue="blue", neutral_hue="slate"))
            heads[path] = theme.head(lang).encode()
    app.add_middleware(Guard, accounts=accounts, heads=heads, public=public)
    return app
