"""حفظ البلاغات والصور في Supabase: الجداول في Postgres، والصور في حاوية خاصة.

الجداول والحاوية معرّفة في supabase/migrations. القيم السرية تُقرأ من .env فقط، ولا تظهر في الواجهة ولا السجلات.
فحص الربط بعد تعبئة .env: ‏python -m balaghat.cloud
"""
from __future__ import annotations

import logging
import queue
import sys
import time
import uuid
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

import httpx
import psycopg
from psycopg.conninfo import conninfo_to_dict
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from .settings import SupabaseConfig
from .store import ComplaintStore, StorageError

log = logging.getLogger("balaghat.cloud")

BUCKET = "complaint-images"
_WRITE_LOCK = 7_260_417          # رقم ثابت يحجزه كل من يكتب، كما يفعل BEGIN IMMEDIATE في SQLite
_KEEP_IDLE, _CHECK_AFTER_S = 4, 5

UNREACHABLE = ("تعذّر الوصول إلى Supabase",
               "تحقق من الإنترنت. إن كان يعمل فافتح لوحة Supabase: المشروع المجاني يتوقف بعد فترة بلا استخدام ويُشغَّل منها. "
               "وإن كانت شبكتك بلا IPv6 فضع رابط Session pooler في SUPABASE_DB_URL.")


def _without_nul(value):
    """‏Postgres يرفض الحرف الصفري داخل النصوص، فيُحذف حتى لا يضيع بلاغ بسببه."""
    if isinstance(value, str):
        return value.replace("\x00", "")
    if isinstance(value, dict):
        return {k: _without_nul(v) for k, v in value.items()}
    return [_without_nul(v) for v in value] if isinstance(value, list) else value


def _explain(exc: psycopg.Error) -> Exception:
    """خطأ Postgres برسالة عربية. التفاصيل التقنية في نافذة التشغيل فقط."""
    text = str(exc).lower()
    if any(x in text for x in ("password authentication failed", "wrong password", "no password supplied")):
        return StorageError("رفض Supabase كلمة مرور قاعدة البيانات",
                            "راجع SUPABASE_DB_PASSWORD في ملف ‎.env‎، أو عيّن كلمة جديدة من إعدادات قاعدة البيانات في لوحة Supabase.")
    if "tenant" in text:
        return StorageError("لم يجد Supabase مشروعك من رابط قاعدة البيانات",
                            "تأكد من لوحة Supabase أن المشروع يعمل وليس متوقفًا، ثم انسخ SUPABASE_DB_URL من زر Connect مرة أخرى.")
    if isinstance(exc, (psycopg.errors.UndefinedTable, psycopg.errors.UndefinedColumn)):
        return StorageError("جداول التطبيق ناقصة أو قديمة في مشروع Supabase", "نفّذ ملفات supabase/migrations في محرر SQL داخل لوحة Supabase.")
    if isinstance(exc, psycopg.errors.ForeignKeyViolation):
        return KeyError("لم يعد هذا البلاغ موجودًا. حدّث اللوحة.")
    log.warning("postgres error: %s: %s", type(exc).__name__, exc)
    if isinstance(exc, (psycopg.OperationalError, psycopg.InterfaceError)):
        return StorageError(*UNREACHABLE)
    return StorageError("رفضت قاعدة البيانات العملية", "لم يُحفظ شيء. التفاصيل في نافذة التشغيل.")


class _Statements:
    """يقبل جمل SQL المشتركة كما كُتبت لـ SQLite (علامة ? مكان القيم)."""

    def __init__(self, conn: psycopg.Connection):
        self._conn = conn

    def execute(self, sql: str, params=()):
        return self._conn.execute(sql.replace("?", "%s"), [_without_nul(p) for p in params])


class PostgresStore(ComplaintStore):
    place_ar = "في Supabase"

    def __init__(self, db_url: str, password: str = ""):
        try:
            given = conninfo_to_dict(db_url)
        except psycopg.Error:
            # from None: نص الخطأ الأصلي قد يحتوي الرابط وفيه كلمة المرور
            raise StorageError("رابط قاعدة البيانات غير صحيح", "انسخ SUPABASE_DB_URL كما يظهر في زر Connect داخل لوحة Supabase.") from None
        self._options = {"sslmode": "require", "connect_timeout": 10, "keepalives_idle": 15, "keepalives_interval": 5, "keepalives_count": 3,
                         "application_name": "balaghat", **given, **({"password": password} if password else {})}
        self._idle: queue.LifoQueue = queue.LifoQueue(maxsize=_KEEP_IDLE)

    # ------------------------------------------------------------------ الاتصال
    def _connect(self) -> psycopg.Connection:
        # prepare_threshold=None لأن Transaction pooler لا يدعم الجمل المجهزة
        return psycopg.connect(**self._options, autocommit=True, prepare_threshold=None, row_factory=dict_row)

    def _take(self) -> psycopg.Connection:
        """اتصال سابق ما زال حيًا، أو اتصال جديد. فتح الاتصال أبطأ من الاستعلام نفسه بكثير."""
        while True:
            try:
                conn, used_at = self._idle.get_nowait()
            except queue.Empty:
                return self._connect()
            try:
                if time.monotonic() - used_at > _CHECK_AFTER_S:
                    conn.execute("SELECT 1")
                return conn
            except psycopg.Error:
                conn.close()

    def _give_back(self, conn: psycopg.Connection) -> None:
        if not conn.closed:
            try:
                self._idle.put_nowait((conn, time.monotonic()))
                return
            except queue.Full:
                conn.close()

    @contextmanager
    def _db(self, write: bool = False):
        try:
            conn = self._take()
            try:
                if write:
                    with conn.transaction():
                        conn.execute("SELECT set_config('lock_timeout', '10s', true)")
                        conn.execute("SELECT pg_advisory_xact_lock(%s)", (_WRITE_LOCK,))
                        yield _Statements(conn)
                else:
                    yield _Statements(conn)
            finally:
                self._give_back(conn)
        except psycopg.Error as exc:
            raise _explain(exc) from exc

    # ------------------------------------------------------------------ صيغة القيم
    @staticmethod
    def _dump(value):
        return None if value is None else Jsonb(_without_nul(value))

    @staticmethod
    def _load(value):
        return value

    @staticmethod
    def _dump_time(value: datetime):
        return value.astimezone()                              # وقت الجهاز مع منطقته الزمنية

    @staticmethod
    def _load_time(value: datetime) -> datetime:
        return value.astimezone().replace(tzinfo=None)         # يعود إلى وقت الجهاز كما في الحفظ المحلي

    # ------------------------------------------------------------------ الفحص
    def check(self) -> None:
        """يتأكد من الاتصال ومن وجود الجداول بأحدث صيغها."""
        with self._db() as db:
            for table, column in (("complaints", "citizen_id"), ("events", "actor"), ("link_reviews", "verdict"), ("followups", "comparison"),
                                  ("users", "prefs"), ("sessions", "expires_at"), ("notifications", "seen")):
                db.execute(f"SELECT {column} FROM {table} LIMIT 1")

    def check_write(self) -> None:
        """يكتب بلاغًا تجريبيًا ويقرؤه ثم يتراجع عنه، فلا يبقى له أثر."""
        class Undo(Exception):
            pass
        try:
            with self._db(write=True) as db:
                db.execute("INSERT INTO complaints (id, created_at, source, text, status, route, priority, urgency, decision) "
                           "VALUES (?,?,?,?,?,?,?,?,?)", ("CHECK", self._dump_time(datetime.now()), "form", "فحص الربط", "in_review",
                                                          "human_review", "normal", "uncertain", self._dump({})))
                if self._find(db, "CHECK").text != "فحص الربط":
                    raise StorageError("لم تعد قاعدة البيانات النص كما كُتب")
                raise Undo
        except Undo:
            pass


class SupabaseImages:
    """صور البلاغات في حاوية خاصة. لا توجد روابط عامة للصور، ويقرؤها خادم التطبيق فقط."""

    def __init__(self, url: str, secret_key: str, transport: httpx.BaseTransport | None = None):
        self._http = httpx.Client(base_url=f"{url.rstrip('/')}/storage/v1", headers={"apikey": secret_key}, timeout=20, transport=transport)

    def _call(self, method: str, path: str, **kw) -> httpx.Response | None:
        """الرد الناجح، أو None إذا كان المطلوب غير موجود."""
        try:
            r = self._http.request(method, path, **kw)
        except httpx.HTTPError as exc:
            log.warning("storage request failed: %s", type(exc).__name__)
            raise StorageError(*UNREACHABLE) from exc
        if r.is_success:
            return r
        try:
            code = str(r.json().get("statusCode", ""))         # خدمة الصور ترسل أحيانًا 400 وداخلها الرمز الحقيقي
        except (ValueError, AttributeError):
            code = ""
        if "404" in (code, str(r.status_code)):
            return None
        log.warning("storage %s returned %s %s", method, r.status_code, code)
        if {code, str(r.status_code)} & {"401", "403"}:
            raise StorageError("رفض Supabase المفتاح السري", "راجع SUPABASE_SECRET_KEY في ملف ‎.env‎. يبدأ المفتاح بـ ‎sb_secret_‎.")
        raise StorageError("تعذّر حفظ الصورة أو قراءتها في Supabase")

    def check(self) -> None:
        r = self._call("GET", f"/bucket/{BUCKET}")
        if r is None:
            raise StorageError("حاوية الصور غير موجودة في مشروع Supabase", "نفّذ ملفات supabase/migrations في محرر SQL داخل لوحة Supabase.")
        if r.json().get("public"):
            raise StorageError("حاوية الصور مفتوحة للعامة", f"اجعل الحاوية {BUCKET} خاصة من صفحة Storage في لوحة Supabase.")

    def save(self, data: bytes) -> str:
        name = f"{uuid.uuid4().hex}.jpg"
        if self._call("POST", f"/object/{BUCKET}/{name}", content=data, headers={"content-type": "image/jpeg"}) is None:
            raise StorageError("حاوية الصور غير موجودة في مشروع Supabase", "نفّذ ملفات supabase/migrations في محرر SQL داخل لوحة Supabase.")
        return name

    def load(self, name: str) -> bytes | None:
        r = self._call("GET", f"/object/{BUCKET}/{Path(name).name}") if name else None
        return r.content if r else None

    def delete(self, name: str) -> None:
        self._call("DELETE", f"/object/{BUCKET}/{Path(name).name}")


def connect(config: SupabaseConfig) -> tuple[PostgresStore, SupabaseImages]:
    """يفتح الاتصالين ويفحصهما، فيظهر أي خطأ في .env عند التشغيل لا عند أول بلاغ."""
    store, images = PostgresStore(config.db_url, config.db_password), SupabaseImages(config.url, config.secret_key)
    store.check()
    images.check()
    return store, images


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    try:
        config = SupabaseConfig.from_env()
        if config is None:
            print("بيانات Supabase غير مكتوبة في ملف .env، فالحفظ الآن على هذا الجهاز.")
            return 1
        store, images = connect(config)
        print("الاتصال بقاعدة البيانات وحاوية الصور: يعمل")
        store.check_write()
        print("كتابة بلاغ وقراءته: تعمل (حُذف البلاغ التجريبي)")
        sample = b"\xff\xd8\xff\xe0balaghat-check\xff\xd9"
        name = images.save(sample)
        try:
            if images.load(name) != sample:
                raise StorageError("الصورة التي عادت من Supabase تختلف عن المرفوعة")
        finally:
            images.delete(name)
        print("رفع صورة وقراءتها: يعمل (حُذفت الصورة التجريبية)")
    except StorageError as exc:
        print(exc.message_ar())
        return 1
    print("الربط مكتمل. شغّل التطبيق: python app.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
