"""التقييم: فصل البيانات، حساب التكلفة، واختيار العتبة. الردود وهمية، فلا تُحفظ أي نتيجة هنا في مجلد reports."""
import json

import pandas as pd
import pytest

from balaghat import gemini_eval as ev
from balaghat import gemini_submit
from balaghat.ai.errors import QuotaExhausted
from balaghat.config import DEPARTMENTS, ROOT
from balaghat.data import load_labeled
from balaghat.settings import CostMatrix

from conftest import analysis_json

COSTS = CostMatrix(missed_urgent=10, wrong_department=2, false_escalation=1, human_review=0.5)


def frame(rows):
    cols = ["true_department", "department", "true_urgent", "urgency", "confidence_signal", "other_reasons"]
    df = pd.DataFrame(rows, columns=cols)
    return df.assign(department_confidence=df["confidence_signal"])


A, B = DEPARTMENTS[0], DEPARTMENTS[1]
PRED = frame([
    (A, A, 0, "non_urgent", 0.95, ""),                     # آلي صحيح
    (A, B, 0, "non_urgent", 0.80, ""),                     # قسم خاطئ بثقة أقل
    (B, B, 1, "non_urgent", 0.70, ""),                     # عاجل فات على Gemini
    (B, B, 1, "urgent", 0.99, "urgent_escalation"),        # عاجل مرفوع لموظف مهما كانت الثقة
    (A, A, 0, "urgent", 0.90, "urgent_escalation"),        # تصعيد غير لازم
])


def test_cost_is_computed_by_hand():
    low = ev.decision_costs(PRED, 0.5, COSTS)
    assert (low["auto"], low["correct_auto"], low["incorrect_auto"], low["missed_urgent_auto"], low["wrong_department_auto"]) == (3, 1, 2, 1, 1)
    assert low["cost"] == 10 + 2 + 1 + 0.5 * 2
    high = ev.decision_costs(PRED, 0.9, COSTS)
    assert (high["auto"], high["incorrect_auto"], high["cost"]) == (1, 0, 1 + 0.5 * 4)
    assert high["urgent_recall"] == 0.5 and high["urgent_sent_to_human"] == 1.0 and high["human_review_rate"] == 0.8


def test_threshold_prefers_safety_then_cost():
    t = ev.choose_threshold(ev.threshold_table(PRED, COSTS))
    assert 0.80 < t <= 0.95
    # حتى لو كانت المراجعة مكلفة جدًا، لا تُختار عتبة تعالج بلاغًا عاجلًا آليًا إذا أمكن تجنب ذلك
    t = ev.choose_threshold(ev.threshold_table(PRED, CostMatrix(missed_urgent=0, human_review=100)))
    assert t > 0.70


def test_validation_sample_covers_training_only(retriever):
    train, dev = load_labeled("train"), load_labeled("dev")
    s = ev.validation_sample(train, retriever.template)
    assert set(s.report_id) <= set(train.report_id) and not set(s.report_id) & set(dev.report_id)
    assert s.template.nunique() == 52 and set(s.department) == set(DEPARTMENTS) and s.text.is_unique and s.urgent.nunique() == 2
    assert s.equals(ev.validation_sample(train.sample(frac=1, random_state=1), retriever.template))


def oracle(service):
    """يرد بالتسمية الصحيحة مع أخطاء معروفة، ليُقاس الحساب لا Gemini."""
    truth = {r.text: r for r in pd.concat([load_labeled("train"), load_labeled("dev")]).itertuples()}

    def handler(call):
        text = json.loads(call["turns"][0].text.split("instructions):\n")[1].split("\n\n")[0])["complaint_text"]
        r = truth.get(text)
        if r is None:
            return analysis_json()
        return analysis_json(department=r.department, urgency="urgent" if r.urgent else "non_urgent", recommendation="human_review" if r.urgent else "auto_process")
    return handler


def test_validation_hides_own_template_and_test_uses_frozen_threshold(make_service, tmp_path, retriever):
    service, t = make_service(handler=oracle(None))
    train, dev = load_labeled("train"), load_labeled("dev")
    sample = ev.validation_sample(train, retriever.template).head(25)
    policy = tmp_path / "policy.json"
    v = ev.run_validation(service, COSTS, out_dir=tmp_path, policy_path=policy, sample=sample)
    for row, call in zip(sample.itertuples(), t.calls):
        sent = call["turns"][0].text
        examples = json.loads(sent.split("\n\nComplaint to analyse")[0].split(":\n", 1)[1]) if sent.startswith("Labelled") else []
        assert all(retriever.template(e["text"]) != row.template for e in examples)
    assert v["department"]["accuracy"] == 1.0 and json.loads(policy.read_text(encoding="utf-8"))["chosen_on"] == "validation"
    r = ev.run_test(service, out_dir=tmp_path, policy_path=policy, rows=dev.head(30))
    assert r["split"] == "test" and r["chosen_threshold"] == v["chosen_threshold"] and r["at_threshold"]["missed_urgent_auto"] == 0
    loaded = ev.load_results(tmp_path)
    assert loaded["test"]["n"] == 30 and len(loaded["validation_predictions"]) == 25
    again = ev.threshold_table(loaded["validation_predictions"], COSTS)       # القراءة من CSV تعطي الحساب نفسه
    assert ev.choose_threshold(again) == v["chosen_threshold"]
    service.client.set_model("gemini-other")
    with pytest.raises(RuntimeError, match="gemini-3.5-flash-lite"):
        ev.run_test(service, out_dir=tmp_path, policy_path=policy, rows=dev.head(2))
    service.client.set_model("gemini-3.5-flash-lite")
    policy.write_text(json.dumps({**json.loads(policy.read_text(encoding="utf-8")), "prompt_version": "old"}), encoding="utf-8")
    with pytest.raises(RuntimeError, match="تعليمات سابقة"):
        ev.run_test(service, out_dir=tmp_path, policy_path=policy, rows=dev.head(2))


def test_interrupted_run_writes_no_metrics_and_resumes_from_cache(make_service, tmp_path, retriever):
    sample = ev.validation_sample(load_labeled("train"), retriever.template).head(6)
    service, t = make_service(analysis_json(), analysis_json(), analysis_json(), QuotaExhausted("day"))
    with pytest.raises(ev.EvaluationIncomplete, match="4 من 6"):
        ev.run_validation(service, COSTS, out_dir=tmp_path / "out", policy_path=tmp_path / "p.json", sample=sample)
    assert not (tmp_path / "out").exists() and not (tmp_path / "p.json").exists()
    t.replies, before = [analysis_json()], len(t.calls)
    ev.run_validation(service, COSTS, out_dir=tmp_path / "out", policy_path=tmp_path / "p.json", sample=sample)
    assert len(t.calls) - before == 3


def test_gemini_submission_format(make_service, tmp_path):
    service, _ = make_service(analysis_json())
    with pytest.raises(RuntimeError, match="gemini_eval"):
        gemini_submit.run(service, out_dir=tmp_path, policy_path=tmp_path / "missing.json")
    policy = tmp_path / "p.json"
    policy.write_text(json.dumps({**ev._meta(service), "confidence_threshold": 0.9, "review_out_of_scope": True}), encoding="utf-8")
    out = gemini_submit.run(service, out_dir=tmp_path, policy_path=policy)
    assert out["checks"]["all_passed"] and (tmp_path / "submission_gemini.csv").read_bytes().startswith(b"\xef\xbb\xbf")


def test_no_gemini_results_means_none(tmp_path):
    assert ev.load_results(tmp_path) == {"validation": None, "test": None, "validation_predictions": None}


def test_evaluation_code_never_reads_submission_file():
    src = (ROOT / "balaghat" / "gemini_eval.py").read_text(encoding="utf-8")
    assert "load_unlabeled_test" not in src and "TEST_CSV" not in src and "reports_test" not in src
