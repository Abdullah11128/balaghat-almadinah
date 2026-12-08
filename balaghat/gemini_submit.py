"""ملف التسليم من Gemini ومحرك القرار: outputs/submission_gemini.csv

يعمل بعد اختيار العتبة (python -m balaghat.gemini_eval)، ولا يغيّر outputs/submission.csv الناتج من النموذج الأساسي.
«غير محسوم» يُكتب عاجلًا (1) احتياطًا، ومساره دائمًا مراجعة موظف.
"""
from __future__ import annotations

import json
import sys

import numpy as np
import pandas as pd

from .ai.service import GeminiService
from .config import OUTPUTS_DIR, ROUTE_AUTO, ROUTE_REVIEW
from .data import load_unlabeled_test
from .gemini_eval import EvaluationIncomplete, _progress, collect, routing_at
from .predict import validate_submission
from .settings import GEMINI_POLICY_PATH, policy_mismatch


def run(service: GeminiService, *, out_dir=OUTPUTS_DIR, policy_path=GEMINI_POLICY_PATH, progress=None) -> dict:
    if not policy_path.exists():
        raise RuntimeError("لا توجد عتبة مختارة بعد. شغّل أولًا: python -m balaghat.gemini_eval")
    policy = json.loads(policy_path.read_text(encoding="utf-8"))
    config = service.client.config
    if stale := policy_mismatch(policy, model=config.model, thinking_level=config.thinking_level):
        raise RuntimeError(f"{stale}. أعد تشغيل التقييم بالإعداد الحالي أولًا.")
    test = load_unlabeled_test()
    pred = collect(service, test, hide_own_template=False, review_out_of_scope=policy["review_out_of_scope"], progress=progress)
    sub = pd.DataFrame({
        "report_id": test["report_id"], "department": pred["department"],
        "urgent": pred["urgency"].isin(["urgent", "uncertain"]).astype(int),
        "route": np.where(routing_at(pred, float(policy["confidence_threshold"])), ROUTE_AUTO, ROUTE_REVIEW)})
    checks = validate_submission(sub, test)
    if not checks["all_passed"]:
        raise AssertionError(f"فشل التحقق من ملف التسليم: {checks}")
    out_dir.mkdir(parents=True, exist_ok=True)
    sub.to_csv(out_dir / "submission_gemini.csv", index=False, encoding="utf-8-sig")
    pred.drop(columns=["true_department", "true_urgent"]).assign(route=sub["route"]).to_csv(
        out_dir / "submission_gemini_detailed.csv", index=False, encoding="utf-8-sig")
    return {"checks": checks, "routes": sub["route"].value_counts().to_dict(), "urgent": int(sub["urgent"].sum())}


def main() -> int:
    from .workflow import ComplaintDesk
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    try:
        print(json.dumps(run(ComplaintDesk().service, progress=_progress("التسليم")), ensure_ascii=False, indent=1))
    except (EvaluationIncomplete, RuntimeError) as exc:
        print(f"\n{exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
