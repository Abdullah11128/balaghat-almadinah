"""محرك القرار: كل بوابة توقف وحدها، والثقة العالية لا تتجاوز الخطر."""
import itertools

import pytest

from balaghat.ai.schemas import ComplaintAnalysis
from balaghat.config import DEPARTMENTS, OUT_OF_SCOPE
from balaghat.engine import Decision, EnginePolicy, decide, failed_analysis_decision

from conftest import analysis_json, image_findings

POLICY = EnginePolicy(confidence_threshold=0.85)
TEXT = "فيه حفرة بالشارع"


def run(policy=POLICY, text=TEXT, district="النرجس", **over):
    return decide(ComplaintAnalysis.model_validate(analysis_json(**over)), text=text, policy=policy, district=district)


def test_clear_safe_complaint_is_automatic():
    d = run()
    assert d.is_auto and d.reasons == [] and d.priority == "normal" and all(g.passed for g in d.gates)


@pytest.mark.parametrize("reason, over", [
    ("urgent_escalation", {"urgency": "urgent"}), ("urgency_uncertain", {"urgency": "uncertain"}),
    ("low_confidence", {"department_confidence": 0.6}), ("low_confidence", {"urgency_confidence": 0.5}),
    ("ambiguous_department", {"is_ambiguous": True}), ("missing_critical_info", {"missing_information": ["problem_description"]}),
    ("text_image_conflict", {"image": image_findings(), "text_image_consistency": "inconsistent"}),
    ("text_image_conflict", {"image": image_findings(), "text_image_consistency": "partially_consistent"}),
    ("outside_jurisdiction", {"department": OUT_OF_SCOPE}), ("gemini_recommends_review", {"recommendation": "human_review"}),
    ("gemini_recommends_review", {"recommendation": "request_information"})])
def test_each_gate_alone_sends_to_human(reason, over):
    d = run(**over)
    assert not d.is_auto and d.reasons == [reason]


def test_missing_location_stops_but_any_location_passes():
    assert run(district="").reasons == ["missing_critical_info"]
    assert run(district="", location_text="جنب المسجد").is_auto
    assert run(missing_information=["image", "details"]).is_auto      # الصورة والتفاصيل لا توقفان وحدهما


@pytest.mark.parametrize("urgency, department", list(itertools.product(["urgent", "uncertain"], DEPARTMENTS)))
def test_danger_is_never_automated_even_with_full_confidence(urgency, department):
    d = run(EnginePolicy(0.0, review_out_of_scope=False), urgency=urgency, department=department, department_confidence=1.0,
            urgency_confidence=1.0, recommendation="auto_process")
    assert not d.is_auto and d.priority in ("critical", "high")


def test_safety_rule_overrides_confident_non_urgent():
    d = run(text="سلك كهرب مكشوف عند المسجد", urgency="non_urgent", urgency_confidence=1.0)
    assert d.urgency == "uncertain" and d.reasons == ["safety_rule_conflict"] and d.safety_rules
    assert run(text="النفايات متكومة بليز بسرعة 😡").is_auto        # النبرة لا تُعد خطرًا
    assert run(text="المنهول مفتوح والأطفال حوله").reasons == ["safety_rule_conflict"] and run(text="أبي محادثة عن النظافة").is_auto


def test_uncertain_department_keeps_urgency():
    d = run(urgency="urgent", department_confidence=0.3, is_ambiguous=True)
    assert d.priority == "critical" and {"urgent_escalation", "low_confidence", "ambiguous_department"} <= set(d.reasons)


def test_out_of_scope_can_be_automated_only_by_setting():
    assert run(EnginePolicy(0.85, review_out_of_scope=False), department=OUT_OF_SCOPE).is_auto


def test_threshold_boundary_and_roundtrip():
    assert run(EnginePolicy(0.95)).is_auto and not run(EnginePolicy(0.96)).is_auto
    d = run(urgency="urgent")
    assert Decision.from_dict(d.to_dict()) == d


def test_failed_analysis_goes_to_human_without_invented_result():
    d = failed_analysis_decision(POLICY, "سلك كهرب مكشوف", "تعذّر الاتصال")
    assert not d.is_auto and d.reasons == ["analysis_failed"] and d.priority == "critical" and d.urgency == "uncertain"
    assert failed_analysis_decision(POLICY, "الحاوية مليانة", "x").priority == "high"
