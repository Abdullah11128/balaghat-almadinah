"""حسابات الدخول: تسجيل المواطن، ودخول الموظف، والجلسات، وتفضيلات كل حساب.

- بوابتان منفصلتان: حساب المواطن لا يدخل بوابة الموظف، والعكس. البريد نفسه يصلح لحسابين منفصلين.
- المواطن يسجل بنفسه. حساب الموظف ينشئه المدير. أول مدير يُنشأ برابط إعداد يظهر في نافذة التشغيل فقط.
- كلمة المرور تُحفظ بصيغة scrypt، ورمز الجلسة يُحفظ ملخصه فقط.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
import threading
import time
from datetime import datetime, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .store import STAFF_ROLES, ComplaintStore, User

CITIZEN, STAFF = "citizen", "staff"
COOKIE = {CITIZEN: "blg_citizen", STAFF: "blg_staff"}        # ملف مستقل لكل بوابة، فيمكن الدخول بالحسابين في متصفح واحد
SESSION_LENGTH = {CITIZEN: timedelta(days=14), STAFF: timedelta(hours=12)}
PASSWORD_MIN, PASSWORD_MAX = 8, 200
_SCRYPT = {"n": 2**15, "r": 8, "p": 1, "maxmem": 64 * 1024 * 1024, "dklen": 32}
_EMAIL = re.compile(r"[^@\s]{1,64}@[^@\s.]+(\.[^@\s.]+)+")
_CACHE_S = 20            # الصفحة الواحدة ترسل عشرات الطلبات، فلا نسأل القاعدة عن الجلسة في كل منها


class AccountError(ValueError):
    """خطأ يُعرض لصاحب الحساب كما هو."""


class Preferences(BaseModel):
    """ما يختاره صاحب الحساب في «الإعدادات»."""

    model_config = ConfigDict(extra="ignore")
    language: Literal["ar", "en"] = "ar"
    theme: Literal["auto", "light", "dark"] = "auto"
    font: Literal["small", "normal", "large", "xlarge"] = "normal"
    notify_status: bool = True      # مواطن: تغيّر حالة بلاغي
    notify_reply: bool = True       # مواطن: رد من البلدية
    notify_urgent: bool = True      # موظف: بلاغ عاجل جديد
    notify_review: bool = True      # موظف: بلاغ ينتظر المراجعة
    desktop: bool = False           # تنبيه يظهر من المتصفح خارج الصفحة
    district: str = Field("", max_length=80)
    address: str = Field("", max_length=300)

    @classmethod
    def of(cls, user: User) -> "Preferences":
        try:
            return cls.model_validate(user.prefs)
        except ValidationError:
            return cls()


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    key = hashlib.scrypt(password.encode(), salt=salt, **_SCRYPT)
    return f"scrypt${base64.b64encode(salt).decode()}${base64.b64encode(key).decode()}"


def check_password(password: str, stored: str) -> bool:
    try:
        _, salt, key = stored.split("$")
        found = hashlib.scrypt(password.encode(), salt=base64.b64decode(salt), **_SCRYPT)
        return hmac.compare_digest(found, base64.b64decode(key))
    except ValueError:
        return False


_NO_ACCOUNT = hash_password(secrets.token_hex(8))      # يُفحص عند بريد غير مسجل، فلا يكشف زمن الرد وجود الحساب


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class Throttle:
    """يوقف المحاولات بعد عدد محدد خلال مدة. محفوظ في الذاكرة لأن التطبيق عملية واحدة."""

    def __init__(self, limit: int, window_s: int, now=time.monotonic):
        self.limit, self.window_s, self._now = limit, window_s, now
        self._hits: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def _recent(self, key: str) -> list[float]:
        since = self._now() - self.window_s
        return [t for t in self._hits.get(key, []) if t > since]

    def blocked(self, key: str, limit: int | None = None) -> bool:
        with self._lock:
            return len(self._recent(key)) >= (limit or self.limit)

    def hit(self, key: str) -> None:
        with self._lock:
            if len(self._hits) > 5000:
                self._hits = {k: r for k in self._hits if (r := self._recent(k))}
            self._hits[key] = [*self._recent(key), self._now()]

    def clear(self, key: str) -> None:
        with self._lock:
            self._hits.pop(key, None)


class Accounts:
    def __init__(self, store: ComplaintStore):
        self.store = store
        self.failures, self.signups = Throttle(5, 300), Throttle(20, 3600)
        self.messages, self.reports = Throttle(60, 3600), Throttle(20, 3600)      # لكل مواطن، حتى لا يستهلك حساب واحد حصة Gemini
        self._cache: dict[str, tuple[User, datetime, float]] = {}
        self._setup_code = secrets.token_urlsafe(18)

    # ------------------------------------------------------------------ المدخلات
    @staticmethod
    def _email(value: str) -> str:
        email = (value or "").strip().lower()
        if len(email) > 254 or not _EMAIL.fullmatch(email):
            raise AccountError("اكتب بريدًا إلكترونيًا صحيحًا.")
        return email

    @staticmethod
    def _name(value: str) -> str:
        name = " ".join((value or "").split())
        if not 2 <= len(name) <= 80:
            raise AccountError("اكتب الاسم من حرفين إلى 80 حرفًا.")
        return name

    @staticmethod
    def _new_password(password: str, email: str = "") -> str:
        if len(password or "") < PASSWORD_MIN:
            raise AccountError(f"كلمة المرور {PASSWORD_MIN} أحرف على الأقل.")
        if len(password) > PASSWORD_MAX:
            raise AccountError("كلمة المرور طويلة جدًا.")
        if len(set(password)) < 4 or password.lower() == email:
            raise AccountError("كلمة المرور سهلة التخمين. اختر غيرها.")
        return password

    # ------------------------------------------------------------------ التسجيل
    def register_citizen(self, *, name: str, email: str, password: str, client: str = "", language: str = "ar") -> User:
        name, email = self._name(name), self._email(email)
        self._new_password(password, email)
        if self.signups.blocked(client):
            raise AccountError("حسابات كثيرة أُنشئت من هذا الجهاز. حاول بعد ساعة.")
        prefs = Preferences(language="en" if language == "en" else "ar").model_dump()
        user = self.store.add_user(email=email, name=name, role="citizen", password_hash=hash_password(password), prefs=prefs)
        if user is None:
            raise AccountError("هذا البريد مسجل. سجّل الدخول بدل إنشاء حساب جديد.")
        self.signups.hit(client)
        return user

    @property
    def setup_code(self) -> str:
        """رمز إنشاء أول مدير، أو نص فارغ إن وُجد مدير."""
        if self._setup_code and self.store.has_admin():
            self._setup_code = ""
        return self._setup_code

    def create_first_admin(self, code: str, *, name: str, email: str, password: str, language: str = "ar") -> User:
        if not self.setup_code or not hmac.compare_digest(code.encode(), self.setup_code.encode()):
            raise AccountError("رابط الإعداد غير صالح. افتح الرابط من نافذة التشغيل.")
        name, email = self._name(name), self._email(email)
        user = self.store.add_user(email=email, name=name, role="admin", password_hash=hash_password(self._new_password(password, email)),
                                   prefs=Preferences(language="en" if language == "en" else "ar").model_dump(), only_first_admin=True)
        if user is None:
            raise AccountError("يوجد مدير بالفعل. سجّل الدخول.")
        self._setup_code = ""
        return user

    # ------------------------------------------------------------------ الدخول والجلسات
    def sign_in(self, portal: str, email: str, password: str, client: str = "") -> User:
        email = (email or "").strip().lower()[:254]
        keys = (f"{portal}|{email}", f"{portal}|ip|{client}")
        if self.failures.blocked(keys[0]) or self.failures.blocked(keys[1], 30):
            raise AccountError("محاولات كثيرة. انتظر خمس دقائق ثم حاول مرة أخرى.")
        user = self.store.user_by_email(email, citizen=portal == CITIZEN)
        ok = check_password((password or "")[:PASSWORD_MAX], user.password_hash if user else _NO_ACCOUNT)
        if not (user and ok):
            for k in keys:
                self.failures.hit(k)
            raise AccountError("البريد أو كلمة المرور غير صحيحة.")
        if not user.active:
            raise AccountError("هذا الحساب موقوف. تواصل مع إدارة البلدية.")
        self.failures.clear(keys[0])
        return user

    def open_session(self, user: User) -> str:
        token = secrets.token_urlsafe(32)
        self.store.add_session(_digest(token), user.id, datetime.now() + SESSION_LENGTH[STAFF if user.is_staff else CITIZEN])
        return token

    def session(self, portal: str, token: str | None) -> User | None:
        """صاحب الجلسة إن كانت سارية وتخص هذه البوابة."""
        if not token:
            return None
        key = _digest(token)
        hit = self._cache.get(key)
        if hit is None or time.monotonic() - hit[2] > _CACHE_S:
            found = self.store.session_user(key)
            if found is None:
                self._cache.pop(key, None)
                return None
            if len(self._cache) > 5000:
                self._cache.clear()
            hit = self._cache[key] = (*found, time.monotonic())
        user, expires_at, _ = hit
        if not user.active or expires_at <= datetime.now() or user.is_staff != (portal == STAFF):
            return None
        return user

    def sign_out(self, token: str | None) -> None:
        if token:
            self._cache.pop(_digest(token), None)
            self.store.end_sessions(token_hash=_digest(token))

    def _forget(self, uid: str) -> None:
        for key in [k for k, v in self._cache.items() if v[0].id == uid]:
            self._cache.pop(key, None)

    # ------------------------------------------------------------------ صاحب الحساب
    def user(self, uid: str | None) -> User:
        """المستخدم الحالي داخل الواجهة. يُقرأ من الذاكرة ما دامت جلسته حديثة."""
        for u, _, at in list(self._cache.values()):
            if u.id == uid and time.monotonic() - at <= _CACHE_S:
                break
        else:
            u = self.store.user(uid) if uid else None
        if u is None or not u.active:
            raise AccountError("انتهت جلستك. سجّل الدخول مرة أخرى.")
        return u

    def save_prefs(self, uid: str, **changes) -> Preferences:
        user = self.user(uid)
        try:
            prefs = Preferences.model_validate({**Preferences.of(user).model_dump(), **changes})
        except ValidationError:
            raise AccountError("تحقق من القيم ثم احفظ مرة أخرى.") from None
        self.store.update_user(uid, prefs=prefs.model_dump())
        self._forget(uid)
        return prefs

    def rename(self, uid: str, name: str) -> User:
        user = self.store.update_user(uid, name=self._name(name))
        self._forget(uid)
        return user

    def change_password(self, uid: str, current: str, new: str, *, keep_token: str | None = None) -> None:
        user = self.user(uid)
        key = f"change|{uid}"
        if self.failures.blocked(key):
            raise AccountError("محاولات كثيرة. انتظر خمس دقائق ثم حاول مرة أخرى.")
        if not check_password((current or "")[:PASSWORD_MAX], user.password_hash):
            self.failures.hit(key)
            raise AccountError("كلمة المرور الحالية غير صحيحة.")
        if current == new:
            raise AccountError("اختر كلمة مرور مختلفة عن الحالية.")
        self.store.update_user(uid, password_hash=hash_password(self._new_password(new, user.email)), must_change_password=False)
        self.store.end_sessions(uid=uid, keep=_digest(keep_token) if keep_token else "")
        self._forget(uid)

    # ------------------------------------------------------------------ المدير
    def _admin(self, uid: str) -> User:
        user = self.user(uid)
        if user.role != "admin":
            raise AccountError("هذه الصفحة للمدير فقط.")
        return user

    require_admin = _admin

    @staticmethod
    def _temporary_password() -> str:
        letters = "abcdefghjkmnpqrstuvwxyz23456789"                   # بلا أحرف متشابهة
        return "-".join("".join(secrets.choice(letters) for _ in range(4)) for _ in range(3))

    def add_staff(self, by: str, *, name: str, email: str, role: str) -> tuple[User, str]:
        """ينشئ حساب موظف بكلمة مرور مؤقتة تظهر للمدير مرة واحدة، ويغيّرها الموظف عند أول دخول."""
        self._admin(by)
        if role not in STAFF_ROLES:
            raise AccountError("اختر نوع الحساب.")
        password = self._temporary_password()
        user = self.store.add_user(email=self._email(email), name=self._name(name), role=role, password_hash=hash_password(password),
                                   prefs=Preferences().model_dump(), must_change_password=True)
        if user is None:
            raise AccountError("يوجد حساب موظف بهذا البريد.")
        return user, password

    def reset_password(self, by: str, uid: str) -> str:
        self._admin(by)
        password = self._temporary_password()
        self.store.update_user(uid, password_hash=hash_password(password), must_change_password=True)
        self.store.end_sessions(uid=uid)
        self._forget(uid)
        return password

    def set_active(self, by: str, uid: str, active: bool) -> User:
        self._admin(by)
        if by == uid and not active:
            raise AccountError("لا يمكنك إيقاف حسابك بنفسك.")
        user = self.store.update_user(uid, active=active)
        if not active:
            self.store.end_sessions(uid=uid)
        self._forget(uid)
        return user

    def set_role(self, by: str, uid: str, role: str) -> User:
        self._admin(by)
        target = self.store.user(uid)
        if target is None or not target.is_staff or role not in STAFF_ROLES:
            raise AccountError("لا يتغير نوع الحساب إلا بين موظف ومدير.")
        if by == uid:
            raise AccountError("لا يمكنك تغيير نوع حسابك بنفسك.")
        user = self.store.update_user(uid, role=role)
        self._forget(uid)
        return user
