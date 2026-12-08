"""صفحات الدخول والتسجيل: HTML عادي قبل دخول أي بوابة."""
from __future__ import annotations

import html
from urllib.parse import quote

from ..accounts import CITIZEN, PASSWORD_MIN, STAFF
from . import theme
from .i18n import tr

PORTAL_AR = {CITIZEN: "بوابة المواطن", STAFF: "بوابة الموظف"}


def esc(value: object) -> str:
    return html.escape(str(value or ""), quote=True)


def _field(lang: str, name: str, label: str, *, kind: str = "text", value: str = "", auto: str = "", hint: str = "", minlength: int = 0) -> str:
    ltr = ' dir="ltr"' if kind in ("email", "password") else ""
    note = f'<div class="small muted" id="{name}-hint">{esc(tr(hint, lang))}</div>' if hint else ""
    described = f' aria-describedby="{name}-hint"' if hint else ""
    least = f' minlength="{minlength}"' if minlength else ""
    return (f'<label for="{name}">{esc(tr(label, lang))}</label><input id="{name}" name="{name}" type="{kind}" value="{esc(value)}" '
            f'autocomplete="{auto}" required{ltr}{least}{described}>{note}')


def _page(lang: str, portal: str, title: str, lead: str, body: str, *, error: str = "", info: str = "", query: str = "") -> str:
    t = lambda s: esc(tr(s, lang))  # noqa: E731
    other, other_label = ("ar", "العربية") if lang == "en" else ("en", "English")
    message = (f'<div class="notice stop" role="alert">{t(error)}</div>' if error else "") + (f'<div class="notice go" role="status">{t(info)}</div>' if info else "")
    switch = (f'<a href="/staff/login">{t("دخول الموظفين")}</a>' if portal == CITIZEN else f'<a href="/citizen/login">{t("بوابة المواطن")}</a>')
    return f"""<!doctype html>
<html lang="{lang}" dir="{theme.direction(lang)}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{t(title)} | {t("بلاغات المدينة")}</title>{theme.head(lang)}<style>{theme.page_css(lang)}</style></head>
<body><main class="blg" dir="{theme.direction(lang)}">
<div class="plate{' staff' if portal == STAFF else ''}"><div class="ar">{t("بلاغات المدينة")}</div><div class="en">{t(PORTAL_AR[portal])}</div></div>
<section class="sheet"><h1>{t(title)}</h1><div class="muted">{t(lead)}</div>{message}{body}</section>
<nav>{switch}<a href="?{esc(query)}lang={other}" lang="{other}">{other_label}</a></nav>
<p class="small muted">{t("موقع تجريبي. للحالات الطارئة اتصل بـ 911.")}</p>
</main></body></html>"""


def login(lang: str, portal: str, *, email: str = "", error: str = "", info: str = "") -> str:
    body = (f'<form method="post" action="/{portal}/login">' + _field(lang, "email", "البريد الإلكتروني", kind="email", value=email, auto="username")
            + _field(lang, "password", "كلمة المرور", kind="password", auto="current-password")
            + f'<button type="submit">{esc(tr("دخول", lang))}</button></form>')
    if portal == CITIZEN:
        body += f'<p class="alt">{esc(tr("ما عندك حساب؟", lang))} <a href="/citizen/register">{esc(tr("أنشئ حسابًا", lang))}</a></p>'
        lead = "أرسل بلاغك وتابع حالته أولًا بأول."
    else:
        lead = "لموظفي البلدية فقط. ينشئ المدير حسابات الموظفين."
    forgot = f'<p class="small muted">{esc(tr("نسيت كلمة المرور؟ يعيّنها لك مدير النظام من صفحة الحسابات.", lang))}</p>'
    return _page(lang, portal, "تسجيل الدخول", lead, body + forgot, error=error, info=info)


def _account_fields(lang: str, name: str, email: str) -> str:
    return (_field(lang, "name", "الاسم", value=name, auto="name") + _field(lang, "email", "البريد الإلكتروني", kind="email", value=email, auto="username")
            + _field(lang, "password", "كلمة المرور", kind="password", auto="new-password", hint=f"{PASSWORD_MIN} أحرف على الأقل", minlength=PASSWORD_MIN)
            + _field(lang, "again", "أعد كتابة كلمة المرور", kind="password", auto="new-password"))


def register(lang: str, *, name: str = "", email: str = "", error: str = "") -> str:
    body = (f'<form method="post" action="/citizen/register">{_account_fields(lang, name, email)}<button type="submit">{esc(tr("أنشئ الحساب", lang))}</button></form>'
            f'<p class="alt">{esc(tr("عندك حساب؟", lang))} <a href="/citizen/login">{esc(tr("سجّل الدخول", lang))}</a></p>')
    return _page(lang, CITIZEN, "حساب جديد", "تحتاجه لمتابعة بلاغاتك واستقبال الردود.", body, error=error)


def setup(lang: str, code: str, *, name: str = "", email: str = "", error: str = "") -> str:
    body = (f'<form method="post" action="/staff/setup"><input type="hidden" name="code" value="{esc(code)}">{_account_fields(lang, name, email)}'
            f'<button type="submit">{esc(tr("أنشئ حساب المدير", lang))}</button></form>')
    return _page(lang, STAFF, "حساب المدير الأول", "يضيف المدير الموظفين ويضبط النظام. تظهر هذه الصفحة مرة واحدة.", body, error=error, query=f"code={quote(code, safe='')}&" if code else "")


def password(lang: str, portal: str, *, error: str = "") -> str:
    body = (f'<form method="post" action="/{portal}/password">' + _field(lang, "current", "كلمة المرور المؤقتة", kind="password", auto="current-password")
            + _field(lang, "password", "كلمة المرور الجديدة", kind="password", auto="new-password", hint=f"{PASSWORD_MIN} أحرف على الأقل", minlength=PASSWORD_MIN)
            + _field(lang, "again", "أعد كتابة كلمة المرور", kind="password", auto="new-password")
            + f'<button type="submit">{esc(tr("احفظ وادخل", lang))}</button></form>')
    return _page(lang, portal, "اختر كلمة مرور جديدة", "دخلت بكلمة مرور مؤقتة. اختر كلمة تعرفها أنت وحدك.", body, error=error)


def closed(lang: str, portal: str, title: str, hint: str) -> str:
    return _page(lang, portal, title, hint, f'<p class="alt"><a href="/{portal}/">{esc(tr("حاول مرة أخرى", lang))}</a></p>')
