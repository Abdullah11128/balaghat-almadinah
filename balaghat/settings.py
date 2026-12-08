"""إعدادات التشغيل: متغيرات البيئة (.env) والإعدادات التي يغيّرها المستخدم من الواجهة.

- مفتاح Gemini وأسرار Supabase تُقرأ من متغيرات البيئة فقط، ولا تُحفظ في أي ملف ولا تُعرض في الواجهة.
- الإعدادات القابلة للتغيير (العتبة، التكاليف، النموذج، اللغة) تُحفظ في storage/settings.json.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .ai.prompts import PROMPT_VERSION
from .config import (COST_FN_URGENT, COST_FP_URGENT, COST_REVIEW, COST_WRONG_DEPT, MODELS_DIR, ROOT)
from .store import StorageError

load_dotenv(ROOT / ".env", override=False)

# أقل نماذج Flash تكلفة بين المستقرة، ومخصص للتصنيف السريع (راجع README لسبب الاختيار).
DEFAULT_MODEL = "gemini-3.5-flash-lite"
SUGGESTED_MODELS = ["gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-4-hydrogen"]

# قيمة مبدئية حذرة تُستخدم فقط قبل تشغيل التقييم واختيار العتبة من بيانات التحقق.
DEFAULT_CONFIDENCE_THRESHOLD = 0.85
GEMINI_POLICY_PATH = MODELS_DIR / "gemini_policy.json"

_PLACEHOLDER_KEYS = {"", "your_api_key", "your_api_key_here", "ضع_مفتاحك_هنا"}
THINKING_LEVELS = {"", "minimal", "low", "medium", "high"}


def storage_dir() -> Path:
    return Path(os.environ.get("BALAGHAT_STORAGE") or ROOT / "storage")


def is_public() -> bool:
    """التطبيق منشور على استضافة يصل إليها الناس، لا على جهازك فقط."""
    return os.environ.get("BALAGHAT_PUBLIC") == "1"


def _int_env(name: str, default: int, lo: int, hi: int) -> int:
    raw = (os.environ.get(name) or "").strip()
    try:
        return min(max(int(raw), lo), hi) if raw else default
    except ValueError:
        return default


@dataclass(frozen=True)
class GeminiConfig:
    """إعدادات الاتصال. المفتاح مستبعد من repr حتى لا يظهر في السجلات."""

    api_key: str = field(default="", repr=False)
    model: str = DEFAULT_MODEL
    thinking_level: str = "low"
    timeout_s: int = 40
    max_retries: int = 3
    requests_per_minute: int = 12
    daily_request_limit: int = 450
    max_output_tokens: int = 4096

    @property
    def has_key(self) -> bool:
        return bool(self.api_key)

    @classmethod
    def from_env(cls) -> "GeminiConfig":
        key = (os.environ.get("GEMINI_API_KEY") or "").strip().strip('"').strip("'")
        level = (os.environ.get("GEMINI_THINKING_LEVEL", "low") or "").strip().lower()
        return cls(
            api_key="" if key.lower() in _PLACEHOLDER_KEYS else key,
            model=(os.environ.get("GEMINI_MODEL") or "").strip() or DEFAULT_MODEL,
            thinking_level=level if level in THINKING_LEVELS else "low",
            timeout_s=_int_env("GEMINI_TIMEOUT_SECONDS", 40, 5, 300),
            max_retries=_int_env("GEMINI_MAX_RETRIES", 3, 0, 8),
            requests_per_minute=_int_env("GEMINI_REQUESTS_PER_MINUTE", 12, 1, 5000),
            daily_request_limit=_int_env("GEMINI_DAILY_REQUEST_LIMIT", 450, 1, 1_000_000),
        )


@dataclass(frozen=True)
class SupabaseConfig:
    """بيانات الحفظ في Supabase. القيم السرية مستبعدة من repr حتى لا تظهر في السجلات."""

    url: str
    db_url: str = field(repr=False)
    db_password: str = field(repr=False)
    secret_key: str = field(repr=False)

    @classmethod
    def from_env(cls) -> "SupabaseConfig | None":
        """None إذا لم يُكتب أي سر، فيبقى الحفظ على الجهاز. البيانات الناقصة خطأ واضح، لا رجوع صامت للحفظ المحلي."""
        def env(name: str) -> str:
            return (os.environ.get(name) or "").strip().strip('"').strip("'")

        url, password, key = env("SUPABASE_URL").rstrip("/"), env("SUPABASE_DB_PASSWORD"), env("SUPABASE_SECRET_KEY")
        db_url = env("SUPABASE_DB_URL").replace(":[YOUR-PASSWORD]@", "@")      # اللوحة تنسخ الرابط بهذا النص مكان كلمة المرور
        try:
            has_password = bool(password or urlsplit(db_url).password)
        except ValueError:
            raise StorageError("رابط قاعدة البيانات غير صحيح", "اترك الرابط كما نسخته من لوحة Supabase، واكتب كلمة المرور في SUPABASE_DB_PASSWORD.") from None
        if not has_password and not key:
            return None
        missing = [name for name, value in (("SUPABASE_URL", url), ("SUPABASE_DB_URL", db_url), ("SUPABASE_DB_PASSWORD", has_password),
                                            ("SUPABASE_SECRET_KEY", key)) if not value]
        if missing:
            raise StorageError("بيانات Supabase ناقصة في ملف ‎.env‎", f"أكمل: {'، '.join(missing)}. أو أفرغ كلمة المرور والمفتاح ليُحفظ كل شيء على جهازك.")
        if not key.startswith("sb_secret_"):
            raise StorageError("SUPABASE_SECRET_KEY ليس المفتاح السري", "انسخ المفتاح الذي يبدأ بـ ‎sb_secret_‎ من Settings ثم API Keys في لوحة Supabase.")
        if not url.startswith("https://"):
            raise StorageError("SUPABASE_URL غير صحيح", "يبدأ الرابط بـ ‎https://‎ وينتهي بـ ‎.supabase.co‎")
        return cls(url=url, db_url=db_url, db_password=password, secret_key=key)


class CostMatrix(BaseModel):
    """أوزان افتراضية قابلة للتعديل. ليست تكاليف رسمية لأي جهة بلدية."""

    model_config = ConfigDict(extra="ignore")
    missed_urgent: float = Field(COST_FN_URGENT, ge=0, le=1000)   # عاجل عولج آليًا كأنه عادي
    wrong_department: float = Field(COST_WRONG_DEPT, ge=0, le=1000)  # وُجّه آليًا لقسم خاطئ
    false_escalation: float = Field(COST_FP_URGENT, ge=0, le=1000)   # غير عاجل رُفع كعاجل
    human_review: float = Field(COST_REVIEW, ge=0, le=1000)          # وقت موظف لبلاغ واحد


class RuntimeSettings(BaseModel):
    """ما يختاره المستخدم في صفحة الإعدادات. None تعني «استخدم القيمة الافتراضية»."""

    model_config = ConfigDict(extra="ignore")
    model: str | None = None
    confidence_threshold: float | None = Field(None, ge=0, le=1)
    review_out_of_scope: bool = True
    language: str = "auto"   # لغة ردود Gemini: auto أو ar أو en
    costs: CostMatrix = Field(default_factory=CostMatrix)


class SettingsStore:
    def __init__(self, path: Path | None = None):
        self.path = Path(path) if path else storage_dir() / "settings.json"

    def load(self) -> RuntimeSettings:
        try:
            return RuntimeSettings.model_validate_json(self.path.read_text(encoding="utf-8"))
        except (OSError, ValidationError, ValueError):
            return RuntimeSettings()

    def save(self, settings: RuntimeSettings) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(settings.model_dump_json(indent=2), encoding="utf-8")
        tmp.replace(self.path)


@dataclass(frozen=True)
class ResolvedThreshold:
    value: float
    source: str      # user | validated | default
    label_ar: str


def load_validated_policy(path: Path = GEMINI_POLICY_PATH) -> dict | None:
    try:
        policy = json.loads(Path(path).read_text(encoding="utf-8"))
        float(policy["confidence_threshold"])
        return policy
    except (OSError, ValueError, KeyError, TypeError):
        return None


def policy_mismatch(policy: dict, *, model: str, thinking_level: str) -> str:
    """العتبة صالحة فقط للنموذج والتعليمات ومستوى التفكير التي قيست بها. يعيد سبب عدم الصلاحية، أو نصًا فارغًا."""
    if policy.get("model") != model:
        return f"العتبة المحفوظة تخص النموذج {policy.get('model')}"
    if policy.get("prompt_version") != PROMPT_VERSION:
        return "العتبة المحفوظة قيست بتعليمات سابقة"
    if policy.get("thinking_level") != thinking_level:
        return "العتبة المحفوظة قيست بمستوى تفكير مختلف"
    return ""


def resolve_threshold(settings: RuntimeSettings, model: str, policy_path: Path = GEMINI_POLICY_PATH, *,
                      thinking_level: str = "low") -> ResolvedThreshold:
    """الأولوية: اختيار المستخدم، ثم العتبة المختارة من بيانات التحقق للإعداد نفسه، ثم قيمة مبدئية."""
    if settings.confidence_threshold is not None:
        return ResolvedThreshold(settings.confidence_threshold, "user", "اختيار يدوي من الإعدادات")
    policy = load_validated_policy(policy_path)
    if policy:
        stale = policy_mismatch(policy, model=model, thinking_level=thinking_level)
        if not stale:
            return ResolvedThreshold(float(policy["confidence_threshold"]), "validated", "مختارة من بيانات التحقق")
        return ResolvedThreshold(DEFAULT_CONFIDENCE_THRESHOLD, "default", f"قيمة مبدئية. {stale}، فأعد التقييم")
    return ResolvedThreshold(DEFAULT_CONFIDENCE_THRESHOLD, "default", "قيمة مبدئية قبل تشغيل التقييم")
