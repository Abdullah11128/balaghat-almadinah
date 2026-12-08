"""سياسة القرار: من الدرجات الخام إلى (القسم، عاجل، تلقائي/مراجعة، الثقة، الأسباب)."""
from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

from .config import (COST_FN_URGENT, COST_FP_URGENT, COST_REVIEW, COST_WRONG_DEPT, OUT_OF_SCOPE,
                     ROUTE_AUTO, ROUTE_REVIEW)

REASONS_AR = {
    "low_dept_conf": "ثقة منخفضة في القسم",
    "urgency_gray_zone": "احتمال الاستعجال قريب من العتبة",
    "rule_model_conflict": "تعارض: قاعدة خطر تقول عاجل والنموذج لا",
    "novel_report": "بلاغ غير مألوف مقارنة ببيانات التدريب",
    "non_arabic": "النص يحوي حروفًا لاتينية (النموذج مدرّب على العربية فقط)",
    "out_of_scope_but_urgent": "تعارض: خارج الاختصاص لكنه يبدو عاجلًا",
    "empty_text": "نص فارغ أو قصير جدًا",
}


@dataclass
class Policy:
    urgent_threshold: float = 0.5
    dept_conf_threshold: float = 0.0
    gray_band: float = 0.0
    novelty_sim_threshold: float = 0.0
    latin_review: bool = True
    conflict_review: bool = True
    rules_override: bool = True

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Policy":
        return cls(**{k: d[k] for k in cls.__dataclass_fields__ if k in d})


def apply_policy(scores: pd.DataFrame, policy: Policy) -> pd.DataFrame:
    """scores يحتوي: department_pred, dept_conf, p_urgent, rule_fired, novelty_sim, has_latin, n_chars."""
    s = scores
    model_urgent = s["p_urgent"].to_numpy() >= policy.urgent_threshold
    rule = s["rule_fired"].to_numpy().astype(bool)
    urgent = model_urgent | (rule & policy.rules_override)

    flags = {
        "low_dept_conf": s["dept_conf"].to_numpy() < policy.dept_conf_threshold,
        "urgency_gray_zone": (np.abs(s["p_urgent"].to_numpy() - policy.urgent_threshold) < policy.gray_band) & ~rule,
        "rule_model_conflict": (rule & ~model_urgent) if policy.conflict_review else np.zeros(len(s), bool),
        "novel_report": s["novelty_sim"].to_numpy() < policy.novelty_sim_threshold,
        "non_arabic": s["has_latin"].to_numpy().astype(bool) if policy.latin_review else np.zeros(len(s), bool),
        "out_of_scope_but_urgent": (s["department_pred"].to_numpy() == OUT_OF_SCOPE) & urgent,
        "empty_text": s["n_chars"].to_numpy() < 3,
    }
    review = np.zeros(len(s), bool)
    for v in flags.values():
        review |= v
    reasons = [[k for k, v in flags.items() if v[i]] for i in range(len(s))]

    urg_conf = np.where(urgent, s["p_urgent"], 1.0 - s["p_urgent"])
    overall = np.minimum(s["dept_conf"].to_numpy(), urg_conf)
    return pd.DataFrame({
        "department": s["department_pred"].to_numpy(),
        "urgent": urgent.astype(int),
        "route": np.where(review, ROUTE_REVIEW, ROUTE_AUTO),
        "dept_confidence": s["dept_conf"].round(4).to_numpy(),
        "urgent_probability": s["p_urgent"].round(4).to_numpy(),
        "urgency_confidence": np.round(urg_conf, 4),
        "confidence": np.round(overall, 4),
        "review_reasons": ["|".join(r) for r in reasons],
    }, index=s.index)


def routing_cost(decisions: pd.DataFrame, y_dept, y_urg, w_fn=COST_FN_URGENT, w_fp=COST_FP_URGENT,
                 w_dept=COST_WRONG_DEPT, w_review=COST_REVIEW) -> dict:
    """التكلفة الافتراضية: أخطاء البلاغات التلقائية + كلفة مراجعة الموظف.
    افتراض متفائل: الموظف يصحح كل بلاغ يراجعه."""
    y_dept = np.asarray(y_dept)
    y_urg = np.asarray(y_urg).astype(int)
    auto = decisions["route"].to_numpy() == ROUTE_AUTO
    pred_u = decisions["urgent"].to_numpy()
    fn = int(((pred_u == 0) & (y_urg == 1) & auto).sum())
    fp = int(((pred_u == 1) & (y_urg == 0) & auto).sum())
    wd = int(((decisions["department"].to_numpy() != y_dept) & auto).sum())
    n_rev = int((~auto).sum())
    cost = w_fn * fn + w_fp * fp + w_dept * wd + w_review * n_rev
    return {"auto": int(auto.sum()), "review": n_rev, "coverage_pct": round(100 * auto.mean(), 1),
            "auto_fn_urgent": fn, "auto_fp_urgent": fp, "auto_wrong_dept": wd,
            "auto_dept_acc_pct": round(100 * (1 - wd / max(auto.sum(), 1)), 1),
            "cost": round(float(cost), 2), "cost_per_report": round(float(cost) / len(decisions), 3)}


def urgency_cost(y_true, y_pred, w_fn=COST_FN_URGENT, w_fp=COST_FP_URGENT) -> float:
    y_true = np.asarray(y_true).astype(int)
    y_pred = np.asarray(y_pred).astype(int)
    fn = ((y_pred == 0) & (y_true == 1)).sum()
    fp = ((y_pred == 1) & (y_true == 0)).sum()
    return float(w_fn * fn + w_fp * fp)
