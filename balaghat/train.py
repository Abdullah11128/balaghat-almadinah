"""التدريب: اختيار النموذج بالتحقق المتقاطع المجمّع على train فقط، ثم تدريب النماذج النهائية.

- التحقق المتقاطع «مجمّع حسب قالب الشكوى» (GroupKFold): كل قالب يقع كله في طيّة واحدة،
  فيقيس الأداء على أنواع شكاوى لم يرها النموذج — وهو تقدير متشائم عمدًا.
- يُحسب أيضًا تحقق متقاطع عشوائي (StratifiedKFold) للمقارنة فقط، ويبيّن تضخّم الأرقام
  عندما تتسرب القوالب بين الطيّات.
- لا يُقرأ dev ولا test هنا.
"""
from __future__ import annotations

import hashlib
import json
import warnings

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, f1_score, roc_auc_score
from sklearn.model_selection import GroupKFold, StratifiedKFold, cross_val_predict

from .config import CV_FOLDS, MODELS_DIR, RANDOM_STATE, REPORTS_DIR, TRAIN_CSV
from .data import load_labeled
from .model import NoveltyScorer, majority_baseline, nb_word_baseline, text_lr
from .text import core_template

warnings.filterwarnings("ignore", category=UserWarning)

DEPT_CANDIDATES = [(k, C) for k in ["word", "char", "char+word"] for C in [0.5, 2.0, 5.0, 20.0]]
URG_CANDIDATES = [(k, C) for k in ["word", "char", "char+word"] for C in [0.5, 2.0, 5.0, 20.0, 50.0, 100.0]]
# قاعدة الاختيار: أفضل نوع ميزات، ثم أصغر C ضمن هذا الهامش من أفضل نتيجة (تفضيل النموذج الأبسط)
TOLERANCE = 0.01


def sha256(path) -> str:
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def _groups(df: pd.DataFrame) -> pd.Series:
    districts = sorted(df["district"].dropna().unique())
    return df["text"].map(lambda t: core_template(t, districts))


def run() -> dict:
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    tr = load_labeled("train")
    X, yd, yu = tr["text"], tr["department"], tr["urgent"].astype(int)
    groups = _groups(tr)
    gkf = GroupKFold(n_splits=CV_FOLDS)
    skf = StratifiedKFold(n_splits=CV_FOLDS, shuffle=True, random_state=RANDOM_STATE)

    # ---------------- القسم ----------------
    dept_rows = []
    for name, est in [("majority", majority_baseline()), ("nb_word", nb_word_baseline())] + \
                     [(f"lr_{k}_C{C}", text_lr(k, C, balanced=True)) for k, C in DEPT_CANDIDATES]:
        oof_g = cross_val_predict(est, X, yd, groups=groups, cv=gkf)
        oof_r = cross_val_predict(est, X, yd, cv=skf)
        dept_rows.append({"model": name,
                          "grouped_cv_macro_f1": round(f1_score(yd, oof_g, average="macro"), 4),
                          "random_cv_macro_f1": round(f1_score(yd, oof_r, average="macro"), 4)})
    dept_cv = pd.DataFrame(dept_rows)
    lr_rows = dept_cv[dept_cv.model.str.startswith("lr_")]
    best_dept = _select(lr_rows, "grouped_cv_macro_f1")
    dk, dC = _parse(best_dept)

    # ---------------- الاستعجال ----------------
    urg_rows, oof_store = [], {}
    for k, C in URG_CANDIDATES:
        name = f"lr_{k}_C{C}"
        est = text_lr(k, C, balanced=True)
        p_g = cross_val_predict(est, X, yu, groups=groups, cv=gkf, method="predict_proba")[:, 1]
        p_r = cross_val_predict(est, X, yu, cv=skf, method="predict_proba")[:, 1]
        oof_store[name] = p_g
        urg_rows.append({"model": name,
                         "grouped_cv_ap": round(average_precision_score(yu, p_g), 4),
                         "grouped_cv_auc": round(roc_auc_score(yu, p_g), 4),
                         "random_cv_ap": round(average_precision_score(yu, p_r), 4),
                         "random_cv_auc": round(roc_auc_score(yu, p_r), 4)})
    urg_cv = pd.DataFrame(urg_rows)
    best_urg = _select(urg_cv, "grouped_cv_ap")
    uk, uC = _parse(best_urg)

    # ---------------- النماذج النهائية (على train فقط) ----------------
    dept_model = text_lr(dk, dC, balanced=True).fit(X, yd)
    urg_model = text_lr(uk, uC, balanced=True).fit(X, yu)
    baselines = {
        "dept_majority": majority_baseline().fit(X, yd),
        "dept_nb_word": nb_word_baseline().fit(X, yd),
        "urg_majority": majority_baseline().fit(X, yu),
    }
    novelty = NoveltyScorer(sorted(tr["district"].dropna().unique())).fit(X)

    joblib.dump(dept_model, MODELS_DIR / "dept_model.joblib")
    joblib.dump(urg_model, MODELS_DIR / "urgency_model.joblib")
    joblib.dump(baselines, MODELS_DIR / "baselines.joblib")
    joblib.dump(novelty, MODELS_DIR / "novelty.joblib")
    pd.DataFrame({"report_id": tr["report_id"], "urgent": yu, "p_urgent_oof_grouped": oof_store[best_urg]}) \
        .to_csv(MODELS_DIR / "train_oof_urgency.csv", index=False)

    dept_cv.to_csv(REPORTS_DIR / "cv_department.csv", index=False)
    urg_cv.to_csv(REPORTS_DIR / "cv_urgency.csv", index=False)
    meta = {
        "train_file_sha256": sha256(TRAIN_CSV),
        "n_train": int(len(tr)),
        "n_groups_core_templates": int(groups.nunique()),
        "cv": f"GroupKFold({CV_FOLDS}) حسب قالب الشكوى (للاختيار) + StratifiedKFold({CV_FOLDS}) عشوائي (للمقارنة)",
        "selected_department_model": {"name": best_dept, "features": dk, "C": dC,
                                      "grouped_cv_macro_f1": float(lr_rows.set_index("model").loc[best_dept, "grouped_cv_macro_f1"]),
                                      "random_cv_macro_f1": float(lr_rows.set_index("model").loc[best_dept, "random_cv_macro_f1"])},
        "selected_urgency_model": {"name": best_urg, "features": uk, "C": uC,
                                   "grouped_cv_ap": float(urg_cv.set_index("model").loc[best_urg, "grouped_cv_ap"]),
                                   "grouped_cv_auc": float(urg_cv.set_index("model").loc[best_urg, "grouped_cv_auc"]),
                                   "random_cv_ap": float(urg_cv.set_index("model").loc[best_urg, "random_cv_ap"])},
        "selection_rule": "أفضل نوع ميزات حسب macro-F1 (القسم) أو Average Precision (الاستعجال) في التحقق المجمّع على train، ثم أصغر C ضمن 0.01 من الأفضل",
        "class_weight": "balanced",
    }
    (MODELS_DIR / "training_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"meta": meta, "dept_cv": dept_cv, "urg_cv": urg_cv}


def _select(rows: pd.DataFrame, metric: str) -> str:
    """أفضل نوع ميزات حسب المقياس، ثم أصغر C ضمن TOLERANCE من أفضل قيمة لذلك النوع."""
    rows = rows.copy()
    rows["kind"] = rows["model"].map(lambda m: _parse(m)[0])
    rows["C"] = rows["model"].map(lambda m: _parse(m)[1])
    best = rows.sort_values(metric, ascending=False).iloc[0]
    same = rows[(rows["kind"] == best["kind"]) & (rows[metric] >= best[metric] - TOLERANCE)]
    return same.sort_values("C").iloc[0]["model"]


def _parse(name: str):
    _, kind, c = name.split("_")
    return kind, float(c[1:])


if __name__ == "__main__":
    out = run()
    print(out["dept_cv"].to_string(index=False))
    print(out["urg_cv"].to_string(index=False))
    print(json.dumps(out["meta"], ensure_ascii=False, indent=1))
