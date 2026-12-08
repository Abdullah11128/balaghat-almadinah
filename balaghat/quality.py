"""درجة اكتمال البلاغ: حساب ثابت ومعلن، لا تقدير من النموذج."""
from __future__ import annotations

from dataclasses import asdict, dataclass

from .ai.schemas import ComplaintAnalysis

WEIGHTS = {"problem_description": 40, "location": 35, "details": 15, "image": 10}
LABELS_AR = {"problem_description": "وصف المشكلة", "location": "الموقع", "details": "تفاصيل مهمة", "image": "صورة"}
ADVICE_AR = {
    "problem_description": "اكتب ما المشكلة بالضبط.",
    "location": "أضف الحي أو أقرب معلم.",
    "details": "أضف المدة أو الحجم أو الموضع الدقيق.",
    "image": "أرفق صورة واضحة إن أمكن بأمان.",
}


@dataclass(frozen=True)
class QualityScore:
    score: int
    present: list[str]
    missing: list[str]

    @property
    def level_ar(self) -> str:
        return "مكتمل" if self.score >= 85 else "كافٍ" if self.score >= 70 else "ناقص"

    @property
    def advice_ar(self) -> list[str]:
        return [ADVICE_AR[m] for m in self.missing]

    def to_dict(self) -> dict:
        return asdict(self)


def score_complaint(a: ComplaintAnalysis, *, has_image: bool, district: str = "", location: str = "") -> QualityScore:
    """الموقع والصورة يُتحقق منهما من الحقول الفعلية، والوصف والتفاصيل من تقييم Gemini."""
    ok = {
        "problem_description": "problem_description" not in a.missing_information,
        "location": any(s.strip() for s in (district, location, a.location_text, a.district)),
        "details": "details" not in a.missing_information,
        "image": has_image and a.image.status in ("clear",),
    }
    present = [k for k in WEIGHTS if ok[k]]
    return QualityScore(sum(WEIGHTS[k] for k in present), present, [k for k in WEIGHTS if not ok[k]])
