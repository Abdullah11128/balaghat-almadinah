"""مخططات الردود المنظمة. كل رد من Gemini يُتحقق منه هنا قبل استخدامه في أي قرار.

ترتيب الحقول مقصود: Gemini يكتب الحقول بترتيب المخطط، فتأتي الأدلة قبل الأحكام.
"""
from __future__ import annotations

import copy
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ..config import DEPARTMENTS

Department = Literal[
    "الطرق والحفريات", "الإنارة", "النظافة", "المياه والصرف",
    "الحدائق والأرصفة", "المخالفات والتشوه البصري", "خارج الاختصاص",
]
DepartmentOrNone = Literal[
    "الطرق والحفريات", "الإنارة", "النظافة", "المياه والصرف",
    "الحدائق والأرصفة", "المخالفات والتشوه البصري", "خارج الاختصاص", "none",
]
Urgency = Literal["urgent", "non_urgent", "uncertain"]
MissingInfo = Literal["location", "problem_description", "image", "details"]
Consistency = Literal["no_image", "consistent", "partially_consistent", "inconsistent", "cannot_determine"]

assert list(Department.__args__) == DEPARTMENTS, "أقسام المخطط لا تطابق أقسام البيانات"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)


class ImageFindings(_Strict):
    status: Literal["no_image", "clear", "unclear", "irrelevant"] = Field(
        description="no_image when no image was attached. unclear when too blurry, dark or distant to judge. "
                    "irrelevant when the image shows no municipal matter.")
    visible_description: str = Field(description="Arabic. Only what is directly visible. Empty when no image.")
    visible_issue: str = Field(description="Arabic. Likely municipal issue visible in the image, or empty.")
    suggested_department: DepartmentOrNone = Field(description="Department suggested by the image alone, or none.")
    urgency_evidence: list[str] = Field(description="Arabic. Visible facts relevant to danger. Empty list if none.")
    limitations: str = Field(description="Arabic. What the image cannot establish (depth, electricity live or not, date...).")


class ComplaintAnalysis(_Strict):
    """التحليل الكامل لبلاغ واحد."""

    input_language: Literal["ar", "en", "mixed"]
    detected_problem: str = Field(min_length=2, description="Arabic. The actual municipal problem in a few words.")
    summary: str = Field(min_length=2, description="Clear one or two sentence summary of the complaint.")
    text_evidence: list[str] = Field(
        description="Up to 4 short quotes copied verbatim from the complaint text that support the decision.")
    image: ImageFindings
    text_image_consistency: Consistency
    consistency_note: str = Field(description="Arabic. Why text and image agree or differ. Empty when no image.")
    hazards: list[str] = Field(description="Arabic. Physical dangers stated or visible. Empty list if none.")
    department_reason: str = Field(min_length=2, description="One sentence: why this department.")
    department: Department
    alternative_department: DepartmentOrNone = Field(
        description="Second plausible department only when it is genuinely plausible, otherwise none.")
    department_confidence: float = Field(ge=0, le=1)
    is_ambiguous: bool = Field(description="True when the text supports two materially different problems or departments.")
    urgency_reason: str = Field(min_length=2, description="One sentence: why this urgency level.")
    urgency: Urgency
    urgency_confidence: float = Field(ge=0, le=1)
    location_text: str = Field(description="Location exactly as the citizen gave it, or empty.")
    district: str = Field(description="District name only, or empty.")
    missing_information: list[MissingInfo]
    recommendation: Literal["auto_process", "human_review", "request_information"]
    recommended_action: str = Field(min_length=2, description="The concrete next step for the municipality.")
    citizen_explanation: str = Field(min_length=2, description="Two or three simple sentences for the citizen.")

    @field_validator("text_evidence", "hazards")
    @classmethod
    def _drop_empty(cls, items: list[str]) -> list[str]:
        return [s.strip() for s in items if s and s.strip()][:6]


class ChatTurnResult(_Strict):
    """رد المساعد في المحادثة، مع مسودة البلاغ حتى هذه اللحظة."""

    reply: str = Field(min_length=1, description="The message shown to the citizen.")
    stage: Literal["collecting", "ready", "off_topic"] = Field(
        description="ready only when the problem and a usable location are both known.")
    complaint_text: str = Field(description="The complaint in full using only facts the citizen gave. Empty if unknown.")
    location_text: str = Field(description="Location details given so far, or empty.")
    district: str = Field(description="District name only, or empty.")
    missing_information: list[MissingInfo]
    image_contradiction: str = Field(description="Arabic. Contradiction between image and words, or empty.")
    immediate_danger: bool = Field(description="True when people may be in danger right now.")


class RepairComparison(_Strict):
    """مقارنة صورة قبل الإصلاح وبعده. وصف للظاهر فقط، لا تأكيد للإصلاح."""

    before_description: str = Field(min_length=2)
    after_description: str = Field(min_length=2)
    same_place: Literal["likely", "unlikely", "cannot_determine"]
    visible_changes: list[str]
    status: Literal["appears_resolved", "partially_resolved", "not_resolved", "cannot_determine"]
    remaining_issues: list[str]
    limitations: str = Field(min_length=2)
    explanation: str = Field(min_length=2)


class LinkAssessment(_Strict):
    """تقدير ارتباط محتمل بين بلاغين. لا يثبت سببًا."""

    explanation: str = Field(min_length=2)
    relation: Literal["possible", "unlikely", "insufficient_information"]
    what_to_check: str = Field(min_length=2, description="What an inspector should check on site.")


class ConnectionCheck(_Strict):
    ok: bool
    message: str


_DROP_KEYS = {"title", "default", "minLength", "maxLength", "pattern", "examples"}


def gemini_schema(model: type[BaseModel]) -> dict:
    """يحوّل مخطط Pydantic إلى JSON Schema مسطّح (بلا ‎$ref‎) بالمفاتيح التي يدعمها Gemini.

    القيود المحذوفة هنا (مثل الطول الأدنى) تظل مطبّقة عند التحقق بـ Pydantic بعد وصول الرد.
    """
    root = model.model_json_schema()
    defs = root.pop("$defs", {})

    def walk(node, in_properties: bool = False):
        if isinstance(node, list):
            return [walk(x) for x in node]
        if not isinstance(node, dict):
            return node
        if "$ref" in node:
            target = copy.deepcopy(defs[node["$ref"].split("/")[-1]])
            target.update({k: v for k, v in node.items() if k != "$ref"})
            return walk(target)
        if in_properties:
            return {k: walk(v) for k, v in node.items()}
        out = {k: walk(v, in_properties=(k == "properties")) for k, v in node.items() if k not in _DROP_KEYS}
        if out.get("type") == "object":
            out["additionalProperties"] = False
        return out

    return walk(root)
