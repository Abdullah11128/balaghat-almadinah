"""اختبارات على المخرجات الفعلية: النموذج المجمّد، ملف التسليم، وعدم استخدام test في التدريب.
تتطلب تشغيل `python -m balaghat.pipeline` أولًا."""
import json
import shutil
from pathlib import Path

import pandas as pd
import pytest

from balaghat.config import DEPARTMENTS, MODELS_DIR, OUTPUTS_DIR, REPORTS_DIR, ROOT, ROUTE_AUTO, ROUTE_REVIEW
from balaghat.data import load_unlabeled_test
from balaghat.predict import SUBMISSION_COLUMNS, validate_submission
from balaghat.predictor import Predictor, verify_frozen

pytestmark = pytest.mark.skipif(not (OUTPUTS_DIR / "submission.csv").exists(),
                                reason="شغّل python -m balaghat.pipeline أولًا")


def test_submission_format_and_ids():
    sub = pd.read_csv(OUTPUTS_DIR / "submission.csv", dtype={"report_id": str})
    test = load_unlabeled_test()
    assert list(sub.columns) == SUBMISSION_COLUMNS
    assert len(sub) == 155
    assert sub.report_id.tolist() == test.report_id.tolist()
    assert sub.department.isin(DEPARTMENTS).all()
    assert set(sub.urgent.unique()) <= {0, 1}
    assert set(sub.route.unique()) <= {ROUTE_AUTO, ROUTE_REVIEW}
    assert validate_submission(sub, test)["all_passed"]


def test_submission_encoding_matches_source_files():
    raw = (OUTPUTS_DIR / "submission.csv").read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")
    assert raw[3:].decode("utf-8").splitlines()[0] == ",".join(SUBMISSION_COLUMNS)


def test_validator_catches_broken_submission():
    sub = pd.read_csv(OUTPUTS_DIR / "submission.csv", dtype={"report_id": str})
    test = load_unlabeled_test()
    bad = sub.iloc[::-1].reset_index(drop=True)
    assert not validate_submission(bad, test)["ids_same_order_as_test"]
    bad = sub.copy()
    bad.loc[0, "urgent"] = 2
    assert not validate_submission(bad, test)["urgent_in_0_1"]
    assert not validate_submission(sub.iloc[:-1], test)["row_count_155"]


def test_submission_reproducible_from_frozen_model():
    sub = pd.read_csv(OUTPUTS_DIR / "submission.csv", dtype={"report_id": str})
    pred = Predictor.load().predict(load_unlabeled_test()["text"].tolist())
    assert pred["department"].tolist() == sub.department.tolist()
    assert pred["urgent"].tolist() == sub.urgent.tolist()
    assert pred["route"].tolist() == sub.route.tolist()


def test_manifest_detects_tampering(tmp_path: Path):
    verify_frozen(MODELS_DIR)
    copy = tmp_path / "models"
    shutil.copytree(MODELS_DIR, copy)
    pol = json.loads((copy / "policy.json").read_text(encoding="utf-8"))
    pol["urgent_threshold"] = 0.99
    (copy / "policy.json").write_text(json.dumps(pol), encoding="utf-8")
    with pytest.raises(RuntimeError):
        verify_frozen(copy)


def test_test_file_not_used_in_training_or_threshold_selection():
    src = {p.name: p.read_text(encoding="utf-8") for p in (ROOT / "balaghat").glob("*.py")}
    readers = {n for n, s in src.items() if "load_unlabeled_test(" in s or "TEST_CSV" in s}
    assert readers <= {"data.py", "config.py", "predict.py", "eda.py", "gemini_submit.py"}, readers
    for name in ["train.py", "evaluate.py", "model.py", "rules.py", "policy.py", "gemini_eval.py", "engine.py", "workflow.py"]:
        assert "reports_test" not in src[name] and "load_unlabeled_test" not in src[name]
    meta = json.loads((MODELS_DIR / "training_meta.json").read_text(encoding="utf-8"))
    assert meta["n_train"] == 496
    # السياسة اختيرت على dev وجُمّدت قبل توليد ملف التسليم
    assert json.loads((MODELS_DIR / "policy.json").read_text(encoding="utf-8"))["chosen_on"] == "dev"
    # وقت التجميد مسجّل داخل الملفين؛ أوقات ملفات النظام تتغير مع النسخ وgit clone
    frozen = json.loads((MODELS_DIR / "manifest.json").read_text(encoding="utf-8"))["frozen_at_utc"]
    assert json.loads((OUTPUTS_DIR / "submission_validation.json").read_text(encoding="utf-8"))["model_frozen_at_utc"] == frozen


def test_metrics_file_has_required_numbers():
    m = json.loads((REPORTS_DIR / "metrics.json").read_text(encoding="utf-8"))
    sel = m["department"]["models"]["tfidf_lr (المختار)"]
    assert 0 <= sel["macro_f1"] <= 1
    assert sel["macro_f1"] > m["department"]["models"]["majority"]["macro_f1"]
    u = m["final_dev_with_policy"]["all_reports"]["urgent"]
    assert {"precision", "recall", "f1"} <= set(u)
    assert 0 < m["urgency_threshold"]["chosen_threshold_fn10"] < 1
