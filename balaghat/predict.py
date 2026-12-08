"""توليد ملف التسليم بعد تجميد النموذج.

الصيغة المفترضة (ملف المشروع لا يحدد صيغة): report_id,department,urgent,route
- report_id: كما في reports_test.csv وبنفس الترتيب
- department: أحد الأقسام السبعة بالعربية كما في بيانات التدريب
- urgent: 0 أو 1 (للبلاغات المحوّلة للموظف هي تسمية مبدئية من النظام)
- route: auto أو human_review
الترميز: UTF-8 مع BOM مثل ملفات المصدر الثلاثة.
"""
from __future__ import annotations

import json

import pandas as pd

from .config import DEPARTMENTS, EXPECTED_ROWS, MODELS_DIR, OUTPUTS_DIR, ROUTE_AUTO, ROUTE_REVIEW
from .data import load_unlabeled_test
from .predictor import Predictor, verify_frozen

SUBMISSION_COLUMNS = ["report_id", "department", "urgent", "route"]


def validate_submission(sub: pd.DataFrame, test: pd.DataFrame) -> dict:
    checks = {
        "columns_exact": list(sub.columns) == SUBMISSION_COLUMNS,
        "row_count_155": len(sub) == EXPECTED_ROWS["test"] == len(test),
        "ids_same_order_as_test": sub["report_id"].tolist() == test["report_id"].tolist(),
        "ids_unique": bool(sub["report_id"].is_unique),
        "department_valid": bool(sub["department"].isin(DEPARTMENTS).all()),
        "urgent_in_0_1": bool(sub["urgent"].isin([0, 1]).all()),
        "route_valid": bool(sub["route"].isin([ROUTE_AUTO, ROUTE_REVIEW]).all()),
        "no_missing_values": bool(sub.notna().all().all()),
    }
    checks["all_passed"] = all(checks.values())
    return checks


def run() -> dict:
    OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
    manifest = verify_frozen(MODELS_DIR)          # يرفض التشغيل إن تغيّر أي ملف بعد التجميد
    predictor = Predictor.load(MODELS_DIR)
    test = load_unlabeled_test()                  # أول وآخر موضع يُقرأ فيه test للتنبؤ
    pred = predictor.predict(test["text"].tolist())

    sub = pd.DataFrame({"report_id": test["report_id"].to_numpy(),
                        "department": pred["department"].to_numpy(),
                        "urgent": pred["urgent"].astype(int).to_numpy(),
                        "route": pred["route"].to_numpy()})
    checks = validate_submission(sub, test)
    if not checks["all_passed"]:
        raise AssertionError(f"فشل التحقق من ملف التسليم: {checks}")
    # نفس ترميز ملفات المصدر (UTF-8 مع BOM) حتى تظهر العربية سليمة في Excel أيضًا
    sub.to_csv(OUTPUTS_DIR / "submission.csv", index=False, encoding="utf-8-sig")

    detailed = pd.concat([test[["report_id", "text"]].reset_index(drop=True), pred.reset_index(drop=True)], axis=1)
    detailed.to_csv(OUTPUTS_DIR / "test_predictions_detailed.csv", index=False, encoding="utf-8-sig")

    summary = {
        "format_assumed": "report_id,department,urgent,route — لا توجد مواصفة في ملف المشروع",
        "encoding": "UTF-8 مع BOM مثل ملفات المصدر",
        "route_values": {ROUTE_AUTO: "تلقائي", ROUTE_REVIEW: "مراجعة موظف"},
        "model_frozen_at_utc": manifest["frozen_at_utc"],
        "checks": checks,
        "n": int(len(sub)),
        "route_counts": sub["route"].value_counts().to_dict(),
        "urgent_counts": {str(k): int(v) for k, v in sub["urgent"].value_counts().items()},
        "department_counts": sub["department"].value_counts().to_dict(),
        "urgent_by_route": {f"{r}|{u}": int(n) for (r, u), n in sub.groupby(["route", "urgent"]).size().items()},
        "review_reason_counts": {k: int(pred["review_reasons"].str.contains(k).sum())
                                 for k in ["low_dept_conf", "urgency_gray_zone", "rule_model_conflict", "novel_report",
                                           "non_arabic", "out_of_scope_but_urgent", "empty_text"]},
        "note": "test غير معنون: لا يمكن حساب أي دقة عليه.",
    }
    (OUTPUTS_DIR / "submission_validation.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


if __name__ == "__main__":
    print(json.dumps(run(), ensure_ascii=False, indent=1))
