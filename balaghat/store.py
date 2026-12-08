"""حفظ البلاغات والحسابات والصور على هذا الجهاز (SQLite ومجلد). كل أرقام لوحة الموظف تأتي من هنا فقط.

- نتيجة Gemini الأصلية لا تتغير: تعديل الموظف يُحفظ في حقول منفصلة ويُسجَّل في سجل الإجراءات.
- الحفظ في Supabase (cloud.py) يرث العمليات نفسها من ComplaintStore، ويغيّر الاتصال وصيغة القيم فقط.
"""
from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from .config import ROUTE_AUTO, ROUTE_REVIEW

STATUS_AR = {
    "pending_analysis": "بانتظار التحليل",
    "in_review": "بانتظار موظف",
    "auto_routed": "وُجّه آليًا",
    "in_progress": "قيد المعالجة",
    "closed": "مغلق",
}
# حالات يضعها الموظف بنفسه، فلا تغيّرها إعادة التحليل
EMPLOYEE_STATUSES = ("in_progress", "closed")
STAFF_ROLES = ("employee", "admin")
# ما يراه المواطن من سجل بلاغه. الملاحظات الداخلية والتصنيف لا تظهر له
PUBLIC_EVENTS = ("submitted", "status", "reply")
SOURCE_AR = {"chat": "محادثة", "form": "نموذج", "dataset": "عينة من بيانات المشروع"}

_SCHEMA = """
CREATE TABLE IF NOT EXISTS complaints (
  id TEXT PRIMARY KEY, created_at TEXT NOT NULL, source TEXT NOT NULL, source_ref TEXT NOT NULL DEFAULT '',
  text TEXT NOT NULL, district TEXT NOT NULL DEFAULT '', location TEXT NOT NULL DEFAULT '',
  image_path TEXT NOT NULL DEFAULT '', image_dhash TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL, route TEXT NOT NULL, priority TEXT NOT NULL, department TEXT NOT NULL DEFAULT '',
  urgency TEXT NOT NULL, ai_model TEXT NOT NULL DEFAULT '', analysis TEXT NOT NULL DEFAULT '',
  decision TEXT NOT NULL, quality TEXT NOT NULL DEFAULT '', examples TEXT NOT NULL DEFAULT '[]',
  error TEXT NOT NULL DEFAULT '', employee_department TEXT NOT NULL DEFAULT '', employee_urgency TEXT NOT NULL DEFAULT '',
  citizen_id TEXT);
CREATE UNIQUE INDEX IF NOT EXISTS one_row_per_dataset_report ON complaints(source_ref) WHERE source_ref <> '';
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY AUTOINCREMENT, complaint_id TEXT NOT NULL, at TEXT NOT NULL, action TEXT NOT NULL, detail TEXT NOT NULL,
  actor TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS link_reviews (
  a TEXT NOT NULL, b TEXT NOT NULL, kind TEXT NOT NULL, verdict TEXT NOT NULL, at TEXT NOT NULL, PRIMARY KEY (a, b, kind));
CREATE TABLE IF NOT EXISTS followups (
  id INTEGER PRIMARY KEY AUTOINCREMENT, complaint_id TEXT NOT NULL, at TEXT NOT NULL, image_path TEXT NOT NULL, comparison TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS users (
  id TEXT PRIMARY KEY, email TEXT NOT NULL, name TEXT NOT NULL, role TEXT NOT NULL, password_hash TEXT NOT NULL,
  active INTEGER NOT NULL DEFAULT 1, must_change_password INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL, prefs TEXT NOT NULL);
CREATE UNIQUE INDEX IF NOT EXISTS users_email_per_portal ON users(email, (role = 'citizen'));
CREATE TABLE IF NOT EXISTS sessions (
  token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL, expires_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS notifications (
  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id TEXT NOT NULL, complaint_id TEXT NOT NULL, at TEXT NOT NULL, kind TEXT NOT NULL,
  detail TEXT NOT NULL DEFAULT '', seen INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS notifications_user ON notifications(user_id, id);
"""
# أعمدة أضيفت بعد أول إصدار، وتُضاف إلى القواعد المحلية القديمة
_ADDED_COLUMNS = {"complaints": ("citizen_id", "TEXT"), "events": ("actor", "TEXT NOT NULL DEFAULT ''")}


@dataclass(frozen=True)
class Complaint:
    id: str
    created_at: datetime
    source: str
    source_ref: str
    text: str
    district: str
    location: str
    image_path: str
    image_dhash: str
    status: str
    route: str
    priority: str
    department: str
    urgency: str
    ai_model: str
    analysis: dict | None
    decision: dict
    quality: dict | None
    examples: list
    error: str
    employee_department: str
    employee_urgency: str
    citizen_id: str | None = None

    @property
    def final_department(self) -> str:
        return self.employee_department or self.department

    @property
    def final_urgency(self) -> str:
        return self.employee_urgency or self.urgency


@dataclass(frozen=True)
class User:
    id: str
    email: str
    name: str
    role: str                          # citizen أو employee أو admin
    password_hash: str = field(repr=False)
    active: bool
    must_change_password: bool
    created_at: datetime
    prefs: dict

    @property
    def is_staff(self) -> bool:
        return self.role in STAFF_ROLES


class StorageError(Exception):
    """تعذّر الحفظ أو القراءة. الرسالة عربية وجاهزة للعرض، ولا تحتوي على أي سر."""

    def __init__(self, title_ar: str, hint_ar: str = "أعد المحاولة بعد قليل."):
        super().__init__(title_ar)
        self.title_ar, self.hint_ar = title_ar, hint_ar

    def message_ar(self) -> str:
        return f"{self.title_ar}. {self.hint_ar}"


def _now() -> datetime:
    return datetime.now().replace(microsecond=0)


class ComplaintStore:
    place_ar = "على هذا الجهاز"

    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._db() as db:
            db.executescript(_SCHEMA)
            for table, (column, kind) in _ADDED_COLUMNS.items():
                if column not in {r["name"] for r in db.execute(f"PRAGMA table_info({table})")}:
                    db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {kind}")

    # ------------------------------------------------------------------ ما يختلف بين قواعد البيانات
    @contextmanager
    def _db(self, write: bool = False):
        """اتصال واحد لعملية واحدة. الكتابة تحجز القاعدة من بدايتها، فلا تتداخل كتابتان."""
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        try:
            with db:
                if write:
                    db.execute("BEGIN IMMEDIATE")
                yield db
        finally:
            db.close()

    @staticmethod
    def _dump(value: dict | list | None):
        return "" if value is None else json.dumps(value, ensure_ascii=False)

    @staticmethod
    def _load(value) -> dict | list | None:
        return json.loads(value) if value else None

    @staticmethod
    def _dump_time(value: datetime):
        return value.isoformat()

    @staticmethod
    def _load_time(value) -> datetime:
        return datetime.fromisoformat(value)

    # ------------------------------------------------------------------ العمليات
    def _row(self, r) -> Complaint:
        d = dict(r)
        d["created_at"] = self._load_time(d["created_at"])
        for k in ("analysis", "decision", "quality", "examples"):
            d[k] = self._load(d[k])
        return Complaint(**d)

    def _find(self, db, cid: str) -> Complaint | None:
        r = db.execute("SELECT * FROM complaints WHERE id=?", (cid,)).fetchone()
        return self._row(r) if r else None

    def _event(self, db, cid: str, action: str, detail: str = "", by: str = "") -> None:
        db.execute("INSERT INTO events (complaint_id, at, action, detail, actor) VALUES (?,?,?,?,?)",
                   (cid, self._dump_time(_now()), action, detail, by))

    def _notify(self, db, users: list[User], kind: str, cid: str, detail: str = "") -> None:
        """تنبيه واحد لكل مستخدم فعّل هذا النوع في إعداداته."""
        for u in users:
            if u.active and u.prefs.get(f"notify_{kind}", True):
                db.execute("INSERT INTO notifications (user_id, complaint_id, at, kind, detail) VALUES (?,?,?,?,?)",
                           (u.id, cid, self._dump_time(_now()), kind, detail))

    def _analysis_fields(self, analysis: dict | None, decision: dict, quality: dict | None, examples: list, model: str, error: str) -> dict:
        pending = analysis is None
        return {
            "analysis": self._dump(analysis), "decision": self._dump(decision), "quality": self._dump(quality),
            "examples": self._dump(examples), "ai_model": model, "error": error,
            "department": (analysis or {}).get("department", ""), "urgency": decision["urgency"],
            "route": decision["route"], "priority": decision["priority"],
            "status": "pending_analysis" if pending else "auto_routed" if decision["route"] == ROUTE_AUTO else "in_review",
        }

    def add(self, *, text: str, source: str, decision: dict, analysis: dict | None = None, quality: dict | None = None,
            examples: list | None = None, model: str = "", error: str = "", district: str = "", location: str = "",
            image_path: str = "", image_dhash: str = "", created_at: datetime | None = None, source_ref: str = "",
            conversation: str = "", citizen_id: str | None = None) -> Complaint:
        at = created_at or _now()
        fields = self._analysis_fields(analysis, decision, quality, examples or [], model, error)
        with self._db(write=True) as db:   # الحجز يمنع تكرار الرقم عند إرسالين متزامنين
            prefix = f"BLG-{at:%y%m%d}-"
            last = db.execute("SELECT MAX(CAST(SUBSTR(id, ?) AS INTEGER)) AS n FROM complaints WHERE id LIKE ?",
                              (len(prefix) + 1, prefix + "%")).fetchone()["n"]
            cid = f"{prefix}{(last or 0) + 1:03d}"
            row = {"id": cid, "created_at": self._dump_time(at), "source": source, "source_ref": source_ref, "text": text,
                   "district": district, "location": location, "image_path": image_path, "image_dhash": image_dhash, "citizen_id": citizen_id, **fields}
            db.execute(f"INSERT INTO complaints ({','.join(row)}) VALUES ({','.join('?' * len(row))})", list(row.values()))
            self._event(db, cid, "submitted", SOURCE_AR.get(source, source))
            if conversation:
                self._event(db, cid, "conversation", conversation)
            if source != "dataset" and fields["status"] != "auto_routed":
                self._notify(db, self._users(db, "role <> 'citizen'"), "urgent" if decision["urgency"] == "urgent" else "review", cid)
            return self._find(db, cid)

    def set_analysis(self, cid: str, *, decision: dict, analysis: dict | None, quality: dict | None,
                     examples: list, model: str, error: str = "", by: str = "") -> Complaint:
        """يحدّث نتيجة التحليل. بلاغ أغلقه موظف أو بدأ معالجته يبقى على حالته."""
        fields = self._analysis_fields(analysis, decision, quality, examples, model, error)
        with self._db(write=True) as db:
            current = self._find(db, cid)
            if current is None:
                raise KeyError(f"لا يوجد بلاغ بالرقم {cid}")
            if current.status in EMPLOYEE_STATUSES:
                fields["status"] = current.status
            db.execute(f"UPDATE complaints SET {','.join(f'{k}=?' for k in fields)} WHERE id=?", [*fields.values(), cid])
            self._event(db, cid, "reanalyzed", model or error, by)
            return self._find(db, cid)

    def get(self, cid: str) -> Complaint | None:
        with self._db() as db:
            return self._find(db, cid)

    def all(self) -> list[Complaint]:
        with self._db() as db:
            return [self._row(r) for r in db.execute("SELECT * FROM complaints ORDER BY created_at DESC, id DESC")]

    def dataset_refs(self) -> set[str]:
        with self._db() as db:
            return {r["source_ref"] for r in db.execute("SELECT source_ref FROM complaints WHERE source_ref <> ''")}

    def for_citizen(self, user_id: str) -> list[tuple[Complaint, list[dict]]]:
        """بلاغات المواطن، ومع كل بلاغ ما يحق له رؤيته من السجل: الاستلام والحالة وردود البلدية."""
        with self._db() as db:
            rows = [self._row(r) for r in db.execute("SELECT * FROM complaints WHERE citizen_id=? ORDER BY created_at DESC, id DESC", (user_id,))]
            marks = ",".join("?" * len(PUBLIC_EVENTS))
            log = db.execute(f"SELECT complaint_id, at, action, detail FROM events WHERE action IN ({marks}) AND complaint_id IN "
                             "(SELECT id FROM complaints WHERE citizen_id=?) ORDER BY id", (*PUBLIC_EVENTS, user_id)).fetchall()
        steps: dict[str, list[dict]] = {}
        for r in log:
            steps.setdefault(r["complaint_id"], []).append({"at": self._load_time(r["at"]), "action": r["action"], "detail": r["detail"]})
        return [(c, steps.get(c.id, [])) for c in rows]

    def employee_update(self, cid: str, *, department: str, urgency: str, status: str, note: str = "", reply: str = "", by: str = "") -> Complaint:
        """يُحفظ القسم والاستعجال تعديلًا من الموظف فقط إن خالفا نتيجة النظام، وإلا بقيا يتبعان أي إعادة تحليل.

        `note` داخلية للموظفين، و`reply` رد يراه المواطن. تغيّر الحالة والرد يصلان المواطن تنبيهًا.
        """
        with self._db(write=True) as db:
            before = self._find(db, cid)
            if before is None:
                raise KeyError(f"لا يوجد بلاغ بالرقم {cid}")
            changes = [f"{label}: {old or '—'} ← {new}" for label, old, new in (
                ("القسم", before.final_department, department), ("الاستعجال", before.final_urgency, urgency),
                ("الحالة", STATUS_AR.get(before.status, before.status), STATUS_AR.get(status, status))) if old != new]
            db.execute("UPDATE complaints SET employee_department=?, employee_urgency=?, status=? WHERE id=?",
                       ("" if department == before.department else department,
                        "" if urgency == before.urgency else urgency, status, cid))
            owner = self._users(db, "id=?", before.citizen_id) if before.citizen_id else []
            if status != before.status:
                self._event(db, cid, "status", status, by)
                self._notify(db, owner, "status", cid, status)
            if reply:
                self._event(db, cid, "reply", reply, by)
                self._notify(db, owner, "reply", cid, reply)
            if changes or note or not reply:
                self._event(db, cid, "employee_update", "، ".join(changes + ([f"ملاحظة: {note}"] if note else [])) or "بلا تغيير", by)
            return self._find(db, cid)

    def events(self, cid: str) -> list[dict]:
        with self._db() as db:
            rows = db.execute("SELECT at, action, detail, actor FROM events WHERE complaint_id=? ORDER BY id", (cid,)).fetchall()
        return [{**dict(r), "at": self._load_time(r["at"]).isoformat()} for r in rows]

    def add_followup(self, cid: str, image_path: str, comparison: dict, by: str = "") -> None:
        with self._db(write=True) as db:
            db.execute("INSERT INTO followups (complaint_id, at, image_path, comparison) VALUES (?,?,?,?)",
                       (cid, self._dump_time(_now()), image_path, self._dump(comparison)))
            self._event(db, cid, "repair_compared", comparison.get("status", ""), by)

    def followups(self, cid: str) -> list[dict]:
        with self._db() as db:
            rows = db.execute("SELECT at, image_path, comparison FROM followups WHERE complaint_id=? ORDER BY id DESC", (cid,)).fetchall()
        return [{**dict(r), "at": self._load_time(r["at"]).isoformat(), "comparison": self._load(r["comparison"])} for r in rows]

    def review_link(self, a: str, b: str, kind: str, verdict: str, by: str = "") -> None:
        a, b = sorted((a, b))
        with self._db(write=True) as db:
            db.execute("INSERT INTO link_reviews (a, b, kind, verdict, at) VALUES (?,?,?,?,?) "
                       "ON CONFLICT (a, b, kind) DO UPDATE SET verdict=excluded.verdict, at=excluded.at",
                       (a, b, kind, verdict, self._dump_time(_now())))
            for cid, other in ((a, b), (b, a)):
                self._event(db, cid, f"link_{verdict}", f"{kind}: {other}", by)

    def link_reviews(self) -> dict[tuple[str, str, str], str]:
        with self._db() as db:
            return {(r["a"], r["b"], r["kind"]): r["verdict"] for r in db.execute("SELECT * FROM link_reviews")}

    def delete_dataset_sample(self) -> int:
        """يحذف نسخ العينة المستوردة للعرض فقط. لا يمس ملفات البيانات ولا بلاغات المواطنين."""
        sample = "(SELECT id FROM complaints WHERE source='dataset')"
        with self._db(write=True) as db:
            for table in ("events", "followups", "notifications"):
                db.execute(f"DELETE FROM {table} WHERE complaint_id IN {sample}")
            db.execute(f"DELETE FROM link_reviews WHERE a IN {sample} OR b IN {sample}")
            return db.execute("DELETE FROM complaints WHERE source='dataset'").rowcount

    # ------------------------------------------------------------------ الحسابات
    def _users(self, db, where: str, *params) -> list[User]:
        """`where` جملة ثابتة من الكود فقط، والقيم تمر في `params`."""
        return [User(**{**dict(r), "active": bool(r["active"]), "must_change_password": bool(r["must_change_password"]),
                        "created_at": self._load_time(r["created_at"]), "prefs": self._load(r["prefs"]) or {}})
                for r in db.execute(f"SELECT * FROM users WHERE {where} ORDER BY created_at, id", params)]

    def add_user(self, *, email: str, name: str, role: str, password_hash: str, prefs: dict, must_change_password: bool = False,
                 only_first_admin: bool = False) -> User | None:
        """None إذا كان البريد مسجلًا في البوابة نفسها، أو إذا طُلب أول مدير وكان هناك مدير."""
        with self._db(write=True) as db:
            if self._users(db, "email=? AND (role='citizen')=?", email, role == "citizen") or (only_first_admin and self._users(db, "role='admin'")):
                return None
            uid = uuid.uuid4().hex
            db.execute("INSERT INTO users (id, email, name, role, password_hash, active, must_change_password, created_at, prefs) VALUES (?,?,?,?,?,?,?,?,?)",
                       (uid, email, name, role, password_hash, True, must_change_password, self._dump_time(_now()), self._dump(prefs)))
            return self._users(db, "id=?", uid)[0]

    def user(self, uid: str) -> User | None:
        with self._db() as db:
            return next(iter(self._users(db, "id=?", uid)), None)

    def user_by_email(self, email: str, *, citizen: bool) -> User | None:
        with self._db() as db:
            return next(iter(self._users(db, "email=? AND (role='citizen')=?", email, citizen)), None)

    def users(self) -> list[User]:
        with self._db() as db:
            return self._users(db, "1=1")

    def has_admin(self) -> bool:
        with self._db() as db:
            return bool(self._users(db, "role='admin'"))

    def update_user(self, uid: str, **changes) -> User:
        """يغيّر الاسم أو الدور أو التفعيل أو كلمة المرور أو التفضيلات. لا يقبل أن يبقى النظام بلا مدير مفعّل."""
        allowed = {"name", "role", "active", "password_hash", "must_change_password", "prefs"}
        if not changes or set(changes) - allowed:
            raise ValueError("حقل غير معروف في الحساب.")
        values = [self._dump(v) if k == "prefs" else v for k, v in changes.items()]
        with self._db(write=True) as db:
            db.execute(f"UPDATE users SET {','.join(f'{k}=?' for k in changes)} WHERE id=?", (*values, uid))
            if {"role", "active"} & set(changes) and not any(u.active for u in self._users(db, "role='admin'")):
                raise ValueError("لا بد من مدير واحد مفعّل على الأقل.")
            found = self._users(db, "id=?", uid)
            if not found:
                raise KeyError("هذا الحساب غير موجود.")
            return found[0]

    def add_session(self, token_hash: str, uid: str, expires_at: datetime) -> None:
        with self._db(write=True) as db:
            db.execute("DELETE FROM sessions WHERE expires_at < ?", (self._dump_time(_now()),))
            db.execute("INSERT INTO sessions (token_hash, user_id, expires_at) VALUES (?,?,?)", (token_hash, uid, self._dump_time(expires_at)))

    def session_user(self, token_hash: str) -> tuple[User, datetime] | None:
        with self._db() as db:
            s = db.execute("SELECT user_id, expires_at FROM sessions WHERE token_hash=?", (token_hash,)).fetchone()
            found = self._users(db, "id=?", s["user_id"]) if s else []
        return (found[0], self._load_time(s["expires_at"])) if found else None

    def end_sessions(self, *, token_hash: str = "", uid: str = "", keep: str = "") -> None:
        """ينهي جلسة واحدة، أو كل جلسات حساب ما عدا `keep`."""
        with self._db(write=True) as db:
            if token_hash:
                db.execute("DELETE FROM sessions WHERE token_hash=?", (token_hash,))
            else:
                db.execute("DELETE FROM sessions WHERE user_id=? AND token_hash<>?", (uid, keep))

    # ------------------------------------------------------------------ التنبيهات
    def notifications(self, uid: str, limit: int = 20) -> list[dict]:
        with self._db() as db:
            rows = db.execute("SELECT id, complaint_id, at, kind, detail, seen FROM notifications WHERE user_id=? ORDER BY id DESC LIMIT ?", (uid, limit)).fetchall()
        return [{**dict(r), "at": self._load_time(r["at"]), "seen": bool(r["seen"])} for r in rows]

    def mark_seen(self, uid: str, up_to: int) -> None:
        with self._db(write=True) as db:
            db.execute("UPDATE notifications SET seen=? WHERE user_id=? AND id<=? AND NOT seen", (True, uid, up_to))


class LocalImages:
    """صور البلاغات في مجلد على هذا الجهاز."""

    def __init__(self, folder: Path):
        self.folder = Path(folder)

    def save(self, data: bytes) -> str:
        self.folder.mkdir(parents=True, exist_ok=True)
        name = f"{uuid.uuid4().hex}.jpg"
        (self.folder / name).write_bytes(data)
        return name

    def load(self, name: str) -> bytes | None:
        """None إذا كان البلاغ بلا صورة أو كان الملف محذوفًا."""
        path = self.folder / Path(name).name if name else None
        return path.read_bytes() if path and path.is_file() else None


def dashboard_stats(complaints: list[Complaint]) -> dict:
    """إحصاءات محسوبة من البلاغات المحفوظة فعلًا."""
    analysed = [c for c in complaints if c.analysis is not None]
    by_department: dict[str, int] = {}
    for c in complaints:
        if c.final_department:
            by_department[c.final_department] = by_department.get(c.final_department, 0) + 1
    return {
        "total": len(complaints),
        "urgent": sum(c.final_urgency == "urgent" for c in complaints),
        "uncertain": sum(c.final_urgency == "uncertain" for c in complaints),
        "auto": sum(c.route == ROUTE_AUTO for c in analysed),
        "review": sum(c.route == ROUTE_REVIEW for c in complaints),
        "waiting": sum(c.status in ("in_review", "pending_analysis") for c in complaints),
        "pending_analysis": sum(c.status == "pending_analysis" for c in complaints),
        "by_department": by_department,
    }
