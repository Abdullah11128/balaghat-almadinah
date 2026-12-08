"""المسار الكامل من الإرسال إلى لوحة الموظف."""
import json

import pytest

from balaghat.ai.errors import QuotaExhausted, ServerError
from balaghat.ai.images import prepare_image
from balaghat.ai.prompts import PROMPT_VERSION
from balaghat.settings import CostMatrix, RuntimeSettings, SettingsStore
from balaghat.store import dashboard_stats

from conftest import analysis_json, image_findings


def test_submit_saves_result_and_real_statistics(make_desk):
    desk, _ = make_desk(analysis_json(), analysis_json(urgency="urgent", urgency_reason="سلك مكشوف", department="الإنارة"))
    a = desk.submit("فيه حفرة بالشارع", source="form", district="النرجس").complaint
    b = desk.submit("سلك كهرب مكشوف", source="chat", district="العليا").complaint
    assert a.status == "auto_routed" and b.status == "in_review" and b.priority == "critical"
    assert a.id != b.id and a.id.startswith("BLG-")
    s = dashboard_stats(desk.store.all())
    assert (s["total"], s["auto"], s["review"], s["urgent"]) == (2, 1, 1, 1) and s["by_department"] == {"الطرق والحفريات": 1, "الإنارة": 1}


def test_empty_dashboard_has_no_numbers(make_desk):
    desk, _ = make_desk(analysis_json())
    assert dashboard_stats(desk.store.all())["total"] == 0 and desk.links() == []


def test_gemini_failure_keeps_complaint_without_fake_classification(make_desk):
    desk, _ = make_desk(ServerError("503"), max_retries=0)
    s = desk.submit("سلك كهرب مكشوف", source="form", district="العليا")
    c = s.complaint
    assert isinstance(s.error, ServerError) and c.status == "pending_analysis" and c.analysis is None and c.department == ""
    assert c.route == "human_review" and c.priority == "critical"
    desk.service.client.transport.replies = [analysis_json(department="الإنارة", urgency="urgent")]
    again = desk.reanalyze(c.id)
    assert again.department == "الإنارة" and again.status == "in_review" and again.error == ""


def test_missing_key_is_reported_and_complaint_kept(make_desk):
    desk, t = make_desk(analysis_json(), api_key="")
    s = desk.submit("حفرة", source="form")
    assert s.error.code == "missing_key" and s.complaint.status == "pending_analysis" and t.calls == []


def test_hazard_in_original_chat_words_is_not_lost(make_desk):
    desk, _ = make_desk(analysis_json())
    c = desk.submit("مشكلة في عمود الإنارة", source="chat", district="العليا", citizen_words="فيه سلك كهرب مكشوف جنب العيال").complaint
    assert c.urgency == "uncertain" and "safety_rule_conflict" in c.decision["reasons"]
    assert any(e["action"] == "conversation" and "سلك كهرب" in e["detail"] for e in desk.store.events(c.id))


def test_employee_override_keeps_original_ai_result(make_desk):
    desk, _ = make_desk(analysis_json())
    c = desk.submit("حفرة", source="form", district="النرجس").complaint
    n = desk.store.employee_update(c.id, department="المياه والصرف", urgency="urgent", status="in_progress", note="تسرب تحت الطريق")
    assert n.final_department == "المياه والصرف" and n.department == "الطرق والحفريات" and n.analysis == c.analysis and n.final_urgency == "urgent"
    assert "تسرب تحت الطريق" in desk.store.events(c.id)[-1]["detail"]


@pytest.mark.parametrize("status", ["closed", "in_progress"])
def test_reanalysis_keeps_status_set_by_employee(make_desk, status):
    desk, _ = make_desk(analysis_json())
    c = desk.submit("حفرة", source="form", district="النرجس").complaint
    desk.store.employee_update(c.id, department=c.final_department, urgency=c.final_urgency, status=status)
    assert desk.reanalyze(c.id).status == status


def test_reanalysis_updates_fields_the_employee_did_not_change(make_desk):
    desk, _ = make_desk(analysis_json(), analysis_json(department="المياه والصرف", urgency="urgent"))
    c = desk.submit("حفرة", source="form", district="النرجس").complaint
    saved = desk.store.employee_update(c.id, department=c.final_department, urgency=c.final_urgency, status="in_progress")
    assert (saved.employee_department, saved.employee_urgency) == ("", "")
    again = desk.reanalyze(c.id)
    assert again.final_department == "المياه والصرف" and again.final_urgency == "urgent"
    desk.store.employee_update(c.id, department="النظافة", urgency="urgent", status="in_progress")
    assert desk.reanalyze(c.id).final_department == "النظافة"       # ما غيّره الموظف فعلًا يبقى


def test_duplicate_is_flagged_and_originals_kept(make_desk):
    desk, _ = make_desk(analysis_json())
    a = desk.submit("فيه حفرة كبيرة بالشارع", source="form", district="النرجس").complaint
    s = desk.submit("لو سمحتوا فيه حفره كبيرة بالشارع", source="form", district="النرجس")
    assert [x.kind for x in s.links] == ["duplicate"] and len(desk.store.all()) == 2
    desk.store.review_link(s.complaint.id, a.id, "duplicate", "dismissed")
    assert desk.links() == [] and len(desk.links(include_dismissed=True)) == 1 and len(desk.store.all()) == 2


def test_before_after_never_closes_complaint(make_desk, photo_bytes):
    compare = {"before_description": "حفرة", "after_description": "طريق مستوٍ", "same_place": "likely", "visible_changes": ["اختفت الحفرة"],
               "status": "appears_resolved", "remaining_issues": [], "limitations": "الصورة لا تثبت جودة الإصلاح.", "explanation": "تبدو الحفرة غير ظاهرة."}
    desk, t = make_desk(analysis_json(image=image_findings(), text_image_consistency="consistent"), compare)
    before, after = prepare_image(photo_bytes()), prepare_image(photo_bytes(seed=4))
    c = desk.submit("حفرة", source="form", district="النرجس", image=before).complaint
    assert desk.compare_repair(c.id, after).data.status == "appears_resolved"
    assert len(t.calls[1]["turns"][0].images) == 2 and desk.store.get(c.id).status == c.status and len(desk.store.followups(c.id)) == 1
    no_photo = desk.store.add(text="x", source="form", decision=c.decision)
    with pytest.raises(ValueError, match="بلا صورة"):
        desk.compare_repair(no_photo.id, after)


def test_sample_import_is_labelled_resumable_and_removable(make_desk):
    replies = [analysis_json(), analysis_json(), QuotaExhausted("day")]
    desk, _ = make_desk(*replies)
    r = desk.import_sample(5)
    assert r.added == 2 and isinstance(r.error, QuotaExhausted) and r.remaining == 122
    mine = desk.store.add(text="بلاغ مواطن", source="form", decision=desk.store.all()[0].decision)
    assert {c.source for c in desk.store.all()} == {"dataset", "form"}
    desk.service.client.transport.replies = [analysis_json()]
    assert desk.import_sample(3).added == 3 and len(desk.store.dataset_refs()) == 5
    assert desk.store.delete_dataset_sample() == 5 and [c.id for c in desk.store.all()] == [mine.id]


def test_settings_persist_and_threshold_priority(make_desk, tmp_path):
    desk, _ = make_desk(analysis_json())
    assert desk.threshold.source == "default"
    policy = tmp_path / "no_policy.json"
    measured = {"model": desk.model, "prompt_version": PROMPT_VERSION, "thinking_level": desk.config.thinking_level, "confidence_threshold": 0.77}
    for changed in ({"prompt_version": "old"}, {"thinking_level": "high"}, {"model": "gemini-old"}):      # عتبة إعداد سابق لا تُطبق
        policy.write_text(json.dumps({**measured, **changed}), encoding="utf-8")
        assert desk.threshold.source == "default" and "أعد التقييم" in desk.threshold.label_ar
    policy.write_text(json.dumps(measured), encoding="utf-8")
    assert desk.threshold.value == 0.77 and desk.threshold.source == "validated"
    desk.update_settings(RuntimeSettings(model="gemini-other", costs=CostMatrix(missed_urgent=30)))
    assert desk.threshold.source == "default" and desk.service.client.config.model == "gemini-other"     # عتبة نموذج لا تُطبق على آخر
    desk.update_settings(RuntimeSettings(confidence_threshold=0.5))
    assert desk.threshold.value == 0.5 and SettingsStore(desk.settings_store.path).load().confidence_threshold == 0.5
    assert "AIza" not in desk.settings_store.path.read_text(encoding="utf-8")
    desk.settings_store.path.write_text("{broken", encoding="utf-8")
    assert desk.settings_store.load() == RuntimeSettings()
