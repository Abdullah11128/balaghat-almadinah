"""ما تشترك فيه البوابتان: رأس الصفحة، والتنبيهات، وإعدادات الحساب."""
from __future__ import annotations

import logging

import gradio as gr

from ..accounts import CITIZEN, COOKIE, PASSWORD_MIN, AccountError, Preferences
from ..ai.images import prepare_image
from ..store import StorageError, User
from ..workflow import ComplaintDesk
from . import render
from .i18n import localize, tr

log = logging.getLogger("balaghat.ui")

REFRESH_S = 25
# تنبيه خارج الصفحة لكل تنبيه جديد مرة واحدة، إن فعّله صاحب الحساب وسمح به المتصفح
_DESKTOP_JS = """() => {
  const d = document.querySelector('[data-blg-new]');
  if (!d) return;
  const key = 'blg_last_' + d.dataset.user, id = Number(d.dataset.blgNew);
  if (id <= Number(localStorage.getItem(key) || 0)) return;
  localStorage.setItem(key, id);
  if (d.dataset.desktop && 'Notification' in window && Notification.permission === 'granted') new Notification(d.dataset.title, { body: d.dataset.body });
}"""
_ASK_PERMISSION_JS = "async (on) => [on && 'Notification' in window ? (await Notification.requestPermission()) === 'granted' : false]"
_LANGUAGE_JS = """(lang) => {
  document.cookie = 'blg_lang=' + lang + '; path=/' + location.pathname.split('/')[1] + '; max-age=31536000; samesite=lax';   // لصفحة الدخول
  location.pathname = location.pathname.replace(/\\/app\\/(ar|en)/, '/app/' + lang);
}"""


def load_image(path: str | None):
    return prepare_image(path) if path else None


class Views:
    """دوال render بلغة الواجهة."""

    def __init__(self, lang: str):
        self._lang = lang

    def __getattr__(self, name: str):
        fn = getattr(render, name)

        def view(*args, **kw):
            return localize(fn(*args, **kw), self._lang)
        return view


class PortalHandlers:
    """`request.username` رقم الحساب كما أثبته الخادم من الجلسة، ولا يأتي من الصفحة."""

    portal = CITIZEN

    def __init__(self, desk: ComplaintDesk, lang: str = "ar"):
        self.desk, self.lang, self.ui = desk, lang, Views(lang)

    def t(self, text: str) -> str:
        return tr(text, self.lang)

    def me(self, request: gr.Request) -> User:
        return self.desk.accounts.user(request.username)

    def _stop(self, exc: Exception) -> gr.Error:
        """رسالة قصيرة فوق الصفحة، للإعدادات والتنبيهات."""
        if isinstance(exc, AccountError):
            return gr.Error(self.t(str(exc)), print_exception=False)
        if not isinstance(exc, StorageError):
            log.exception("unexpected interface error")
        return gr.Error(self.t("تعذّر الحفظ الآن. حاول بعد قليل."), print_exception=False)

    # ------------------------------------------------------------------ الرأس والتنبيهات
    def hello(self, request: gr.Request) -> str:
        try:
            user = self.me(request)
        except (AccountError, StorageError):
            return ""
        return self.ui.masthead(user.name, user.role)

    def bell(self, last_id, open_panel: bool, request: gr.Request):
        """المخرجات: زر التنبيهات، القائمة، بيانات تنبيه الجهاز، آخر تنبيه معروف."""
        try:
            user = self.me(request)
            items = self.desk.store.notifications(user.id)
        except (AccountError, StorageError):
            return (gr.skip(),) * 4
        unread = [n for n in items if not n["seen"]]
        newest = items[0]["id"] if items else 0
        label = self.t("التنبيهات") + (f" ({len(unread)})" if unread else "")
        fresh = [n for n in unread if n["id"] > last_id] if last_id is not None else []
        if fresh:
            gr.Info(self.t(render.notification_title(fresh[0])), title=self.t("تنبيه جديد"))
        data = self.ui.desktop_data(items[0], user.id[:8], Preferences.of(user).desktop) if unread and not items[0]["seen"] else ""
        return gr.Button(label, variant="primary" if unread else "secondary"), self.ui.notifications(items) if open_panel else gr.skip(), data, newest

    def toggle_bell(self, is_open: bool, request: gr.Request):
        """المخرجات: زر التنبيهات، القائمة، هل القائمة مفتوحة. فتحها يعني أن صاحبها رآها."""
        if is_open:
            return gr.skip(), gr.HTML(visible=False), False
        try:
            user = self.me(request)
            items = self.desk.store.notifications(user.id)
            if items and not items[0]["seen"]:
                self.desk.store.mark_seen(user.id, items[0]["id"])
        except Exception as exc:  # noqa: BLE001
            raise self._stop(exc) from None
        return gr.Button(self.t("التنبيهات"), variant="secondary"), gr.HTML(self.ui.notifications(items), visible=True), True

    # ------------------------------------------------------------------ الإعدادات
    def load_settings(self, request: gr.Request):
        """المخرجات بترتيب SETTINGS ثم الاسم والبريد."""
        try:
            user = self.me(request)
        except (AccountError, StorageError):
            return (gr.skip(),) * (len(self.settings_fields()) + 2)
        prefs = Preferences.of(user).model_dump() | {"language": self.lang}
        return (*(prefs[k] for k in self.settings_fields()), user.name, user.email)

    @classmethod
    def settings_fields(cls) -> tuple[str, ...]:
        return ("language", "theme", "font", "desktop",
                *(("notify_status", "notify_reply", "district", "address") if cls.portal == CITIZEN else ("notify_urgent", "notify_review")))

    def _save(self, request: gr.Request, **changes) -> Preferences:
        try:
            return self.desk.accounts.save_prefs(request.username, **changes)
        except Exception as exc:  # noqa: BLE001
            raise self._stop(exc) from None

    def save_look(self, theme, font, request: gr.Request):
        self._save(request, theme=theme, font=font)

    def save_language(self, language, request: gr.Request):
        self._save(request, language=language)

    def save_alerts(self, first, second, request: gr.Request):
        keys = ("notify_status", "notify_reply") if self.portal == CITIZEN else ("notify_urgent", "notify_review")
        self._save(request, **dict(zip(keys, (bool(first), bool(second)))))
        gr.Info(self.t("حُفظت إعدادات التنبيهات"))

    def save_desktop(self, allowed, request: gr.Request):
        try:
            was_on = Preferences.of(self.me(request)).desktop
        except Exception as exc:  # noqa: BLE001
            raise self._stop(exc) from None
        self._save(request, desktop=bool(allowed))
        if not allowed and not was_on:       # ضغط «تفعيل» لكن المتصفح رفض
            gr.Warning(self.t("المتصفح يمنع التنبيهات من هذا الموقع. اسمح بها من إعدادات المتصفح ثم فعّلها هنا."))
        return bool(allowed)

    def save_name(self, name, request: gr.Request):
        try:
            user = self.desk.accounts.rename(request.username, name)
        except Exception as exc:  # noqa: BLE001
            raise self._stop(exc) from None
        gr.Info(self.t("حُفظ الاسم"))
        return self.ui.masthead(user.name, user.role)

    def save_password(self, current, new, again, request: gr.Request):
        """بقية الأجهزة تخرج من الحساب، وهذا الجهاز يبقى داخلًا."""
        try:
            if new != again:
                raise AccountError("كلمتا المرور غير متطابقتين.")
            self.desk.accounts.change_password(request.username, current, new, keep_token=request.cookies.get(COOKIE[self.portal]))
        except Exception as exc:  # noqa: BLE001
            raise self._stop(exc) from None
        gr.Info(self.t("تغيّرت كلمة المرور"))
        return "", "", ""


def portal_header(h: PortalHandlers, demo: gr.Blocks) -> gr.HTML:
    """رأس الصفحة مع زر التنبيهات. يعيد مكوّن الرأس ليُحدَّث عند تغيير الاسم."""
    with gr.Row(equal_height=False):
        with gr.Column(scale=5, min_width=300):
            top = gr.HTML()
        with gr.Column(scale=1, min_width=150):
            bell = gr.Button(h.t("التنبيهات"), size="md")
            gr.HTML(h.ui.sign_out_link(h.portal))
    panel, data = gr.HTML(visible=False), gr.HTML()
    last, is_open = gr.State(None), gr.State(False)
    out = [bell, panel, data, last]
    demo.load(h.hello, None, [top], show_progress="hidden")
    tick = gr.Timer(REFRESH_S)
    for trigger in (demo.load, tick.tick):
        trigger(h.bell, [last, is_open], out, show_progress="hidden", concurrency_limit=8).then(None, None, None, js=_DESKTOP_JS)
    bell.click(h.toggle_bell, [is_open], [bell, panel, is_open], show_progress="hidden")
    return top


def settings_tab(h: PortalHandlers, demo: gr.Blocks, top: gr.HTML, districts: list | None = None) -> None:
    """محتوى تبويب الإعدادات. كل اختيار يُحفظ فور تغييره، ما عدا الحقول المكتوبة."""
    t, f = h.t, {}
    with gr.Row():
        with gr.Column(min_width=300):
            with gr.Group():
                f["language"] = gr.Radio([("العربية", "ar"), ("English", "en")], value=h.lang, label=t("اللغة"))
                f["theme"] = gr.Radio([(t("حسب الجهاز"), "auto"), (t("فاتح"), "light"), (t("داكن"), "dark")], value="auto", label=t("المظهر"))
                f["font"] = gr.Radio([(t("صغير"), "small"), (t("عادي"), "normal"), (t("كبير"), "large"), (t("كبير جدًا"), "xlarge")], value="normal", label=t("حجم الخط"))
            with gr.Group():
                if h.portal == CITIZEN:
                    f["notify_status"] = gr.Checkbox(True, label=t("نبّهني عند تغيّر حالة بلاغي"))
                    f["notify_reply"] = gr.Checkbox(True, label=t("نبّهني عند رد البلدية"))
                else:
                    f["notify_urgent"] = gr.Checkbox(True, label=t("نبّهني عند وصول بلاغ عاجل"))
                    f["notify_review"] = gr.Checkbox(True, label=t("نبّهني عند وصول بلاغ ينتظر المراجعة"))
                f["desktop"] = gr.Checkbox(False, label=t("أظهر التنبيهات على شاشة الجهاز"), info=t("تظهر ما دامت هذه الصفحة مفتوحة في المتصفح، ولو كنت في تبويب آخر"))
        with gr.Column(min_width=300):
            with gr.Group():
                name = gr.Textbox(label=t("الاسم"), max_length=80)
                email = gr.Textbox(label=t("البريد الإلكتروني"), interactive=False)
                save_name = gr.Button(t("احفظ الاسم"))
            if h.portal == CITIZEN:
                with gr.Group():
                    f["district"] = gr.Dropdown(districts, label=t("الحي"), value="", allow_custom_value=True)
                    f["address"] = gr.Textbox(label=t("عنواني"), lines=2, max_length=300, placeholder=t("الشارع، رقم المبنى، أقرب معلم"),
                                              info=t("احفظه مرة واحدة، ثم أضفه إلى أي بلاغ بضغطة"))
                    save_address = gr.Button(t("احفظ العنوان"))
                save_address.click(h.save_address, [f["district"], f["address"]], None)
            with gr.Accordion(t("تغيير كلمة المرور"), open=False):
                current = gr.Textbox(label=t("كلمة المرور الحالية"), type="password")
                new = gr.Textbox(label=t("كلمة المرور الجديدة"), type="password", info=t(f"{PASSWORD_MIN} أحرف على الأقل"))
                again = gr.Textbox(label=t("أعد كتابة كلمة المرور"), type="password")
                save_password = gr.Button(t("غيّر كلمة المرور"))
    look = [f["theme"], f["font"]]
    for box in look:
        box.input(None, look, None, js="(theme, font) => window.blgUi(theme, font)")
        box.input(h.save_look, look, None, show_progress="hidden")
    f["language"].input(h.save_language, [f["language"]], None).success(None, [f["language"]], None, js=_LANGUAGE_JS)
    alerts = [f[k] for k in (("notify_status", "notify_reply") if h.portal == CITIZEN else ("notify_urgent", "notify_review"))]
    for box in alerts:
        box.input(h.save_alerts, alerts, None, show_progress="hidden")
    f["desktop"].input(h.save_desktop, [f["desktop"]], [f["desktop"]], js=_ASK_PERMISSION_JS, show_progress="hidden")
    save_name.click(h.save_name, [name], [top])
    save_password.click(h.save_password, [current, new, again], [current, new, again])
    demo.load(h.load_settings, None, [*(f[k] for k in h.settings_fields()), name, email], show_progress="hidden")
