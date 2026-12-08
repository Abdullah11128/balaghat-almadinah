"""محرك القرار: يقرر هل يُعالج البلاغ آليًا أم يراجعه موظف.

منفصل عن Gemini عمدًا. ‏Gemini يفهم البلاغ ويوصي، والمحرك يطبّق قواعد ثابتة ومكشوفة:
يمر البلاغ على بوابات مستقلة، ويكفي أن توقفه بوابة واحدة ليذهب إلى موظف.
ثقة Gemini العالية لا تتجاوز بوابة الخطر أبدًا.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

from .ai.schemas import ComplaintAnalysis
from .config import OUT_OF_SCOPE, ROUTE_AUTO, ROUTE_REVIEW
from .rules import match_safety

REASONS_AR = {
    "urgent_escalation": "بلاغ عاجل يُصعَّد لموظف",
    "urgency_uncertain": "مؤشرات خطر غير محسومة",
    "safety_rule_conflict": "قاعدة سلامة رصدت خطرًا وGemini صنّفه غير عاجل",
    "low_confidence": "إشارة الثقة أقل من العتبة",
    "ambiguous_department": "البلاغ يحتمل أكثر من قسم",
    "missing_critical_info": "الموقع أو وصف المشكلة ناقص",
    "text_image_conflict": "الصورة لا تطابق النص",
    "outside_jurisdiction": "خارج اختصاص البلدية",
    "gemini_recommends_review": "Gemini أوصى بعدم المعالجة الآلية",
    "analysis_failed": "لم يكتمل تحليل Gemini",
}
PRIORITY_AR = {"critical": "حرجة", "high": "مرتفعة", "normal": "عادية"}
URGENCY_AR = {"urgent": "عاجل", "non_urgent": "غير عاجل", "uncertain": "غير محسوم"}


@dataclass(frozen=True)
class EnginePolicy:
    confidence_threshold: float
    review_out_of_scope: bool = True


@dataclass(frozen=True)
class Gate:
    code: str
    label: str
    passed: bool
    detail: str


@dataclass(frozen=True)
class Decision:
    route: str
    priority: str
    urgency: str                       # بعد قواعد السلامة
    confidence_signal: float
    threshold: float
    reasons: list[str] = field(default_factory=list)
    gates: list[Gate] = field(default_factory=list)
    safety_rules: list[str] = field(default_factory=list)

    @property
    def is_auto(self) -> bool:
        return self.route == ROUTE_AUTO

    @property
    def reasons_ar(self) -> list[str]:
        return [REASONS_AR[r] for r in self.reasons]

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Decision":
        return cls(**{**d, "gates": [Gate(**g) for g in d.get("gates", [])]})


def confidence_signal(a: ComplaintAnalysis) -> float:
    """إشارة الثقة = الأقل بين ثقة القسم وثقة الاستعجال كما ذكرهما Gemini. ليست احتمالًا معايرًا."""
    return min(a.department_confidence, a.urgency_confidence)


def decide(a: ComplaintAnalysis, *, text: str, policy: EnginePolicy, district: str = "", location: str = "") -> Decision:
    rules = match_safety(text)
    rule_conflict = rules.fired and a.urgency == "non_urgent"
    urgency = "uncertain" if rule_conflict else a.urgency
    signal = confidence_signal(a)
    has_location = any(s.strip() for s in (district, location, a.location_text, a.district))
    no_problem = "problem_description" in a.missing_information
    missing = [n for n, bad in (("الموقع", not has_location), ("وصف المشكلة", no_problem)) if bad]

    gates: list[Gate] = []

    def gate(code: str, label: str, passed: bool, ok: str, bad: str) -> None:
        gates.append(Gate(code, label, passed, ok if passed else bad))

    if a.urgency == "uncertain":
        gate("urgency_uncertain", "الخطر", False, "", a.urgency_reason)
    else:
        gate("urgent_escalation", "الخطر", a.urgency == "non_urgent", "لم يجد Gemini خطرًا مباشرًا", a.urgency_reason)
    gate("safety_rule_conflict", "قواعد السلامة", not rule_conflict,
         "متوافقة مع تقدير Gemini" if rules.fired else "لم تُرصد عبارة خطر", "رُصد: " + "، ".join(rules.groups))
    gate("low_confidence", "إشارة الثقة", signal >= policy.confidence_threshold,
         f"{signal:.2f} من حد أدنى {policy.confidence_threshold:.2f}", f"{signal:.2f} أقل من الحد {policy.confidence_threshold:.2f}")
    alt = "" if a.alternative_department == "none" else f": {a.department} أو {a.alternative_department}"
    gate("ambiguous_department", "وضوح القسم", not a.is_ambiguous, "قسم واحد واضح", f"يحتمل أكثر من تفسير{alt}")
    gate("missing_critical_info", "اكتمال المعلومات", not missing, "المشكلة والموقع معروفان", "ناقص: " + " و".join(missing))
    conflict = a.text_image_consistency in ("inconsistent", "partially_consistent")
    gate("text_image_conflict", "تطابق النص والصورة", not conflict,
         "لا توجد صورة" if a.text_image_consistency == "no_image" else
         "الصورة لا تكفي للحكم" if a.text_image_consistency == "cannot_determine" else "متطابقان",
         a.consistency_note or "الصورة لا تطابق الوصف")
    gate("outside_jurisdiction", "الاختصاص", not (a.department == OUT_OF_SCOPE and policy.review_out_of_scope),
         "ضمن الاختصاص" if a.department != OUT_OF_SCOPE else "خارج الاختصاص، والمعالجة الآلية مسموحة في الإعدادات",
         "لا يُغلق بلاغ خارج الاختصاص دون موظف")
    gate("gemini_recommends_review", "توصية Gemini", a.recommendation == "auto_process",
         "معالجة آلية", "طلب معلومات إضافية" if a.recommendation == "request_information" else "مراجعة موظف")

    reasons = [g.code for g in gates if not g.passed]
    priority = "critical" if urgency == "urgent" else "high" if urgency == "uncertain" else "normal"
    return Decision(route=ROUTE_REVIEW if reasons else ROUTE_AUTO, priority=priority, urgency=urgency,
                    confidence_signal=round(signal, 4), threshold=policy.confidence_threshold,
                    reasons=reasons, gates=gates, safety_rules=rules.groups)


def failed_analysis_decision(policy: EnginePolicy, text: str, detail: str) -> Decision:
    """عند فشل Gemini لا يُخمَّن أي تصنيف: يذهب البلاغ إلى موظف، وتُرفع أولويته إن رصدت القواعد خطرًا."""
    rules = match_safety(text)
    return Decision(route=ROUTE_REVIEW, priority="critical" if rules.fired else "high", urgency="uncertain",
                    confidence_signal=0.0, threshold=policy.confidence_threshold, reasons=["analysis_failed"],
                    gates=[Gate("analysis_failed", "تحليل Gemini", False, detail)], safety_rules=rules.groups)
