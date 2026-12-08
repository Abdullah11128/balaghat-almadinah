"""أدوات الاختبار. ‏Gemini الوهمي هنا فقط، ولا يستورده أي ملف من التطبيق."""
import io
import json
import os
import sys
import uuid
from pathlib import Path
from types import SimpleNamespace

import psycopg
import pytest
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from balaghat.ai.cache import MinuteLimiter, ResponseCache  # noqa: E402
from balaghat.ai.client import GeminiClient, RawResponse  # noqa: E402
from balaghat.ai.retrieval import ExampleRetriever  # noqa: E402
from balaghat.ai.service import GeminiService  # noqa: E402
from balaghat.accounts import Accounts, hash_password  # noqa: E402
from balaghat.cloud import PostgresStore  # noqa: E402
from balaghat.settings import GeminiConfig  # noqa: E402
from balaghat.store import ComplaintStore  # noqa: E402
from balaghat.workflow import ComplaintDesk  # noqa: E402

FAKE_KEY = "AIza" + "FAKEKEYFORTESTS0000"
PASSWORD = "only-for-tests-1"
HASH = hash_password(PASSWORD)
MIGRATIONS = ROOT / "supabase" / "migrations"
TEST_PG = os.environ.get("BALAGHAT_TEST_PG", "")


def analysis_json(**over) -> dict:
    base = {
        "input_language": "ar", "detected_problem": "حفرة في الطريق", "summary": "بلاغ عن حفرة في الشارع.", "text_evidence": ["حفرة"],
        "image": {"status": "no_image", "visible_description": "", "visible_issue": "", "suggested_department": "none",
                  "urgency_evidence": [], "limitations": ""},
        "text_image_consistency": "no_image", "consistency_note": "", "hazards": [], "department_reason": "المشكلة في سطح الطريق.",
        "department": "الطرق والحفريات", "alternative_department": "none", "department_confidence": 0.97, "is_ambiguous": False,
        "urgency_reason": "لا يوجد خطر مباشر مذكور.", "urgency": "non_urgent", "urgency_confidence": 0.95, "location_text": "", "district": "",
        "missing_information": ["image"], "recommendation": "auto_process", "recommended_action": "جدولة صيانة الطريق.",
        "citizen_explanation": "صنّفنا بلاغك ضمن الطرق لأن المشكلة حفرة في الشارع.",
    }
    return {**base, **over}


def image_findings(**over) -> dict:
    return {"status": "clear", "visible_description": "طريق فيه تلف ظاهر.", "visible_issue": "تلف في الأسفلت", "suggested_department": "الطرق والحفريات",
            "urgency_evidence": [], "limitations": "لا تبيّن الصورة عمق الحفرة.", **over}


def chat_json(**over) -> dict:
    return {"reply": "وش نوع المشكلة؟", "stage": "collecting", "complaint_text": "", "location_text": "", "district": "",
            "missing_information": ["problem_description", "location"], "image_contradiction": "", "immediate_danger": False, **over}


class FakeTransport:
    """يعيد ردودًا مكتوبة في الاختبار، أو يرفع أخطاء، ويسجل كل ما أُرسل."""

    def __init__(self, *replies, handler=None):
        self.replies, self.handler, self.calls = list(replies), handler, []

    def send(self, config, system, turns, schema):
        self.calls.append({"config": config, "system": system, "turns": turns, "schema": schema})
        reply = self.handler(self.calls[-1]) if self.handler else self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(reply, Exception):
            raise reply
        if isinstance(reply, RawResponse):
            return reply
        return RawResponse(text=reply if isinstance(reply, str) else json.dumps(reply, ensure_ascii=False), prompt_tokens=100, output_tokens=50)


@pytest.fixture(scope="session")
def retriever():
    return ExampleRetriever()


@pytest.fixture
def make_client(tmp_path):
    def build(*replies, handler=None, **cfg):
        sleeps = []
        transport = FakeTransport(*replies, handler=handler)
        config = GeminiConfig(**{"api_key": FAKE_KEY, "requests_per_minute": 1000, "daily_request_limit": 5000, **cfg})
        client = GeminiClient(config, ResponseCache(tmp_path / "cache.db"), transport=transport,
                              limiter=MinuteLimiter(config.requests_per_minute, sleep=sleeps.append), sleep=sleeps.append)
        client.sleeps = sleeps
        return client, transport
    return build


@pytest.fixture
def make_service(make_client, retriever):
    def build(*replies, **kw):
        client, transport = make_client(*replies, **kw)
        return GeminiService(client, retriever), transport
    return build


@pytest.fixture
def make_desk(make_service, tmp_path):
    def build(*replies, **kw):
        service, transport = make_service(*replies, **kw)
        desk = ComplaintDesk(config=service.client.config, storage=tmp_path / "storage", service=service, policy_path=tmp_path / "no_policy.json")
        return desk, transport
    return build


@pytest.fixture
def photo_bytes():
    def build(seed: int = 0, size=(640, 480), fmt="JPEG", **save) -> bytes:
        img = Image.new("RGB", size, (110, 110, 112))
        d = ImageDraw.Draw(img)
        d.rectangle([0, 0, size[0], size[1] // 3], fill=(150, 190, 220))
        x = 60 + seed * 70
        d.ellipse([x, size[1] // 2, x + 180, size[1] // 2 + 90], fill=(35, 32, 30))
        buf = io.BytesIO()
        img.save(buf, fmt, **save)
        return buf.getvalue()
    return build


# ------------------------------------------------------------------ الحسابات
def add_people(store) -> dict:
    """مواطنان وموظف ومدير، وكلمة مرورهم جميعًا PASSWORD."""
    return {key: store.add_user(email=f"{key}@example.test", name=name, role=role, password_hash=HASH, prefs={})
            for key, name, role in (("citizen", "Sara", "citizen"), ("other", "Omar", "citizen"), ("employee", "Khalid", "employee"), ("admin", "Mona", "admin"))}


def as_user(user, token: str | None = None):
    """ما تراه دوال الواجهة من الطلب: رقم الحساب كما أثبته الخادم."""
    return SimpleNamespace(username=user.id if user else None, cookies={"blg_staff": token, "blg_citizen": token} if token else {})


# ------------------------------------------------------------------ التخزين
@pytest.fixture
def pg_url():
    if not TEST_PG:
        pytest.skip("BALAGHAT_TEST_PG غير مضبوط")
    name = f"balaghat_test_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(TEST_PG, autocommit=True) as admin:
        assert admin.info.host in ("127.0.0.1", "localhost"), "الاختبارات على خادم محلي فقط"
        for role in ("anon", "authenticated"):
            admin.execute(f"DO $$ BEGIN CREATE ROLE {role}; EXCEPTION WHEN duplicate_object THEN NULL; END $$")
        admin.execute(f"CREATE DATABASE {name}")
    url = psycopg.conninfo.make_conninfo(TEST_PG, dbname=name)
    with psycopg.connect(url, autocommit=True) as db:
        db.execute("GRANT USAGE ON SCHEMA public TO anon, authenticated")
        for f in sorted(MIGRATIONS.glob("*.sql")):
            if "bucket" not in f.name:                       # حاوية الصور تحتاج خدمة Storage، وهي في Supabase فقط
                db.execute(f.read_text(encoding="utf-8"))
    yield url
    with psycopg.connect(TEST_PG, autocommit=True) as admin:
        admin.execute(f"DROP DATABASE {name} WITH (FORCE)")


@pytest.fixture(params=["sqlite", "postgres"])
def store(request, tmp_path):
    if request.param == "sqlite":
        return ComplaintStore(tmp_path / "c.db")
    return PostgresStore(psycopg.conninfo.make_conninfo(request.getfixturevalue("pg_url"), sslmode="disable"))


@pytest.fixture
def accounts(store):
    return Accounts(store)
