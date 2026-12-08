"""التقييم على dev، جداول التكلفة/التغطية، اختيار العتبات، ثم تجميد النموذج.

تنبيه منهجي: العتبات وسياسة المراجعة تُختار على dev نفسه، فأرقام dev بعد الاختيار
متفائلة وليست قياسًا مستقلًا. للتحقق الجزئي نختار عتبة ثانية من تنبؤات التدريب
خارج الطيّة (OOF) ونطبقها على dev.
"""
from __future__ import annotations

import itertools
import json
import warnings

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import (accuracy_score, average_precision_score, confusion_matrix, f1_score,
                             precision_recall_fscore_support, roc_auc_score)

from .config import (COST_FN_URGENT, COST_FP_URGENT, COST_REVIEW, COST_WRONG_DEPT, DEPARTMENTS,
                     MODELS_DIR, REPORTS_DIR, ROUTE_AUTO, ROUTE_REVIEW, SENS_DEPT_COSTS, SENS_FN_WEIGHTS,
                     SENS_REVIEW_COSTS)
from .data import load_labeled
from .policy import REASONS_AR, Policy, apply_policy, routing_cost, urgency_cost
from .predictor import Predictor, write_manifest
from .rules import naive_tone_predict
from .text import core_template

warnings.filterwarnings("ignore", category=UserWarning)

# شبكة أدق عند القيم المنخفضة لأن التكلفة تعاقب تمرير العاجل بشدة
THRESHOLDS = [0.01, 0.02, 0.03, 0.04] + [round(x, 2) for x in np.arange(0.05, 0.951, 0.05)]
GRID_DEPT_CONF = [0.0, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8]
GRID_BAND = [0.0, 0.05, 0.1, 0.15, 0.2, 0.25]
GRID_NOVELTY = [0.0, 0.6, 0.7, 0.8, 0.9]


def prf(y, p) -> dict:
    P, R, F, _ = precision_recall_fscore_support(y, p, average="binary", zero_division=0)
    tn, fp, fn, tp = confusion_matrix(y, p, labels=[0, 1]).ravel()
    return {"precision": round(P, 4), "recall": round(R, 4), "f1": round(F, 4),
            "tp": int(tp), "fp": int(fp), "fn": int(fn), "tn": int(tn)}


def pick_threshold(costs: dict[float, float]) -> float:
    """أقل تكلفة؛ عند التعادل نأخذ الوسيط من العتبات المتعادلة (الأدنى من الوسطين لصالح الأمان)."""
    best = min(costs.values())
    tied = sorted(t for t, c in costs.items() if abs(c - best) < 1e-9)
    return tied[(len(tied) - 1) // 2]


def threshold_table(y, p, rule) -> pd.DataFrame:
    rows = []
    for t in THRESHOLDS:
        for mode in ["model", "hybrid"]:
            pred = (p >= t).astype(int) if mode == "model" else ((p >= t) | rule).astype(int)
            m = prf(y, pred)
            row = {"mode": mode, "threshold": t, **m, "flagged_urgent": int(pred.sum())}
            for w in SENS_FN_WEIGHTS:
                row[f"cost_fn{int(w)}"] = urgency_cost(y, pred, w_fn=w)
            rows.append(row)
    return pd.DataFrame(rows)


def neighbours(t: float) -> list[float]:
    i = THRESHOLDS.index(t)
    return THRESHOLDS[max(i - 1, 0): i + 2]


def optimise_routing(scores, y_dept, y_urg, t, w_fn, w_fp, w_dept, w_review):
    """يختار معاملات المراجعة على dev باختيار «متين»:
    نقلل أسوأ تكلفة عبر عتبة الاستعجال وجارتيها في الشبكة (t-، t، t+)، لأن العتبة نفسها
    مقدّرة من 124 بلاغًا فقط. عند التعادل نفضّل الأمان: عاجل فائت أقل، ثم أخطاء تلقائية أقل
    (إنذار خاطئ + قسم خاطئ)، ثم تغطية أعلى، ثم الوسيط بين المتعادلين تمامًا."""
    rows = []
    for dc, band, nov in itertools.product(GRID_DEPT_CONF, GRID_BAND, GRID_NOVELTY):
        costs = {}
        for tn in neighbours(t):
            pol_n = Policy(urgent_threshold=tn, dept_conf_threshold=dc, gray_band=band, novelty_sim_threshold=nov)
            costs[tn] = routing_cost(apply_policy(scores, pol_n), y_dept, y_urg, w_fn, w_fp, w_dept, w_review)
        c = costs[t]
        rows.append({"dept_conf_threshold": dc, "gray_band": band, "novelty_sim_threshold": nov, **c,
                     "robust_cost": max(v["cost"] for v in costs.values())})
    grid = pd.DataFrame(rows)
    grid["auto_errors"] = grid["auto_fp_urgent"] + grid["auto_wrong_dept"]
    keys = ["robust_cost", "auto_fn_urgent", "auto_errors", "auto", "cost"]
    grid = grid.sort_values(keys, ascending=[True, True, True, False, True])
    top = grid.iloc[0]
    tied = grid[(grid[keys] == top[keys]).all(axis=1)] \
        .sort_values(["dept_conf_threshold", "gray_band", "novelty_sim_threshold"])
    pick = tied.iloc[(len(tied) - 1) // 2]
    pol = Policy(urgent_threshold=t, dept_conf_threshold=float(pick.dept_conf_threshold),
                 gray_band=float(pick.gray_band), novelty_sim_threshold=float(pick.novelty_sim_threshold))
    cost = routing_cost(apply_policy(scores, pol), y_dept, y_urg, w_fn, w_fp, w_dept, w_review)
    cost["robust_cost"] = float(pick.robust_cost)
    return pol, cost, grid


def run() -> dict:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    tr, dv = load_labeled("train"), load_labeled("dev")
    districts = sorted(tr["district"].dropna().unique())
    train_cores = set(tr["text"].map(lambda t: core_template(t, districts)))
    dv_seen = dv["text"].map(lambda t: core_template(t, districts)).isin(train_cores).to_numpy()

    pred = Predictor.load(MODELS_DIR, verify_manifest=False)
    base = joblib.load(MODELS_DIR / "baselines.joblib")
    meta = json.loads((MODELS_DIR / "training_meta.json").read_text(encoding="utf-8"))
    scores = pred.raw_scores(dv["text"])
    y_dept, y_urg = dv["department"].to_numpy(), dv["urgent"].to_numpy().astype(int)
    p, rule = scores["p_urgent"].to_numpy(), scores["rule_fired"].to_numpy().astype(bool)

    # ---------------- القسم ----------------
    dept = {}
    for name, yhat in [("majority", base["dept_majority"].predict(dv["text"])),
                       ("nb_word", base["dept_nb_word"].predict(dv["text"])),
                       ("tfidf_lr (المختار)", scores["department_pred"].to_numpy())]:
        dept[name] = {"macro_f1": round(f1_score(y_dept, yhat, average="macro"), 4),
                      "accuracy": round(accuracy_score(y_dept, yhat), 4),
                      "macro_f1_seen_templates": round(f1_score(y_dept[dv_seen], yhat[dv_seen], average="macro"), 4),
                      "accuracy_unseen_templates": round(accuracy_score(y_dept[~dv_seen], yhat[~dv_seen]), 4)}
    yhat_d = scores["department_pred"].to_numpy()
    P, R, F, S = precision_recall_fscore_support(y_dept, yhat_d, labels=DEPARTMENTS, zero_division=0)
    per_class = [{"department": d, "precision": round(a, 3), "recall": round(b, 3), "f1": round(c, 3), "support": int(s)}
                 for d, a, b, c, s in zip(DEPARTMENTS, P, R, F, S)]
    cm = confusion_matrix(y_dept, yhat_d, labels=DEPARTMENTS)
    pd.DataFrame(cm, index=DEPARTMENTS, columns=DEPARTMENTS).to_csv(REPORTS_DIR / "dev_confusion_department.csv")

    # ---------------- الاستعجال (قبل اختيار العتبة) ----------------
    urg = {
        "majority (الكل غير عاجل)": prf(y_urg, base["urg_majority"].predict(dv["text"]).astype(int)),
        "naive_tone_keywords (بسرعة/😡/ولا أحد تحرك)": prf(y_urg, np.array(naive_tone_predict(dv["text"]))),
        "rules_only (قواعد الخطر)": prf(y_urg, rule.astype(int)),
        "model@0.5": prf(y_urg, (p >= 0.5).astype(int)),
        "hybrid@0.5 (نموذج أو قاعدة)": prf(y_urg, ((p >= 0.5) | rule).astype(int)),
    }
    urg_rank = {"average_precision": round(average_precision_score(y_urg, p), 4),
                "roc_auc": round(roc_auc_score(y_urg, p), 4)}
    for k, v in urg.items():
        v["cost_fn10"] = COST_FN_URGENT * v["fn"] + COST_FP_URGENT * v["fp"]

    # ---------------- جدول العتبات + اختيار العتبة ----------------
    tt = threshold_table(y_urg, p, rule)
    tt.to_csv(REPORTS_DIR / "threshold_cost_table.csv", index=False)
    hyb = tt[tt["mode"] == "hybrid"]
    chosen_t = {int(w): pick_threshold(dict(zip(hyb.threshold, hyb[f"cost_fn{int(w)}"]))) for w in SENS_FN_WEIGHTS}
    t_star = chosen_t[int(COST_FN_URGENT)]

    # فحص استقلالية: عتبة مختارة من OOF على train (dev لم يُستخدم فيها)
    oof = pd.read_csv(MODELS_DIR / "train_oof_urgency.csv")
    oof_costs = {t: urgency_cost(oof.urgent, (oof.p_urgent_oof_grouped >= t).astype(int)) for t in THRESHOLDS}
    t_oof = pick_threshold(oof_costs)
    independent = {
        "threshold_from_train_oof": t_oof,
        "dev_model_only": prf(y_urg, (p >= t_oof).astype(int)),
        "dev_hybrid": prf(y_urg, ((p >= t_oof) | rule).astype(int)),
    }

    # ---------------- سياسة المراجعة ----------------
    pol, pol_cost, grid = optimise_routing(scores, y_dept, y_urg, t_star, COST_FN_URGENT, COST_FP_URGENT,
                                           COST_WRONG_DEPT, COST_REVIEW)
    grid.to_csv(REPORTS_DIR / "routing_grid.csv", index=False)
    # للمقارنة: الاختيار غير المتين (أقل تكلفة عند t فقط، ثم أعلى تغطية)
    naive_best = grid.sort_values(["cost", "auto"], ascending=[True, False]).iloc[0]
    naive_pol = Policy(urgent_threshold=t_star, dept_conf_threshold=float(naive_best.dept_conf_threshold),
                       gray_band=float(naive_best.gray_band), novelty_sim_threshold=float(naive_best.novelty_sim_threshold))

    reps = {
        "كل البلاغات تلقائية (بلا مراجعة)": Policy(urgent_threshold=t_star, latin_review=False, conflict_review=False),
        "فحوص التعارض واللغة فقط": Policy(urgent_threshold=t_star),
        "+ ثقة القسم ≥ 0.4": Policy(urgent_threshold=t_star, dept_conf_threshold=0.4),
        "أقل تكلفة عند العتبة فقط (غير متين)": naive_pol,
        "السياسة المختارة (متينة)": pol,
    }
    rep_rows = []
    for name, rp in reps.items():
        c = routing_cost(apply_policy(scores, rp), y_dept, y_urg)
        robust = max(routing_cost(apply_policy(scores, Policy(**{**rp.to_dict(), "urgent_threshold": tn})),
                                  y_dept, y_urg)["cost"] for tn in neighbours(t_star))
        rep_rows.append({"policy": name, **rp.to_dict(), **c, "robust_cost": robust})
    rep_rows.append({"policy": "كل البلاغات للموظف", "auto": 0, "review": len(dv), "coverage_pct": 0.0,
                     "auto_fn_urgent": 0, "auto_fp_urgent": 0, "auto_wrong_dept": 0,
                     "cost": COST_REVIEW * len(dv), "cost_per_report": COST_REVIEW,
                     "robust_cost": COST_REVIEW * len(dv)})
    coverage_table = pd.DataFrame(rep_rows)
    coverage_table.to_csv(REPORTS_DIR / "coverage_cost_table.csv", index=False)

    # ---------------- تحليل الحساسية ----------------
    sens = []
    for wfn, wrev, wdep in itertools.product(SENS_FN_WEIGHTS, SENS_REVIEW_COSTS, SENS_DEPT_COSTS):
        t_w = pick_threshold(dict(zip(hyb.threshold, [urgency_cost(y_urg, ((p >= t) | rule).astype(int), w_fn=wfn)
                                                     for t in hyb.threshold])))
        p_w, c_w, g_w = optimise_routing(scores, y_dept, y_urg, t_w, wfn, COST_FP_URGENT, wdep, wrev)
        c_base = routing_cost(apply_policy(scores, pol), y_dept, y_urg, wfn, COST_FP_URGENT, wdep, wrev)
        sens.append({"w_fn": wfn, "w_review": wrev, "w_dept": wdep, "best_threshold": t_w,
                     "best_dept_conf": p_w.dept_conf_threshold, "best_gray_band": p_w.gray_band,
                     "best_novelty": p_w.novelty_sim_threshold, "best_coverage_pct": c_w["coverage_pct"],
                     "robust_choice_cost": c_w["cost"], "min_possible_cost": float(g_w["cost"].min()),
                     "chosen_policy_cost": c_base["cost"],
                     "regret_vs_min": round(c_base["cost"] - float(g_w["cost"].min()), 2)})
    sens_df = pd.DataFrame(sens)
    sens_df.to_csv(REPORTS_DIR / "sensitivity.csv", index=False)

    # ---------------- أداء السياسة المختارة على dev (متفائل) ----------------
    dec = apply_policy(scores, pol)
    auto = (dec["route"] == ROUTE_AUTO).to_numpy()
    final = {
        "all_reports": {
            "department_macro_f1": round(f1_score(y_dept, dec.department, average="macro"), 4),
            "department_accuracy": round(accuracy_score(y_dept, dec.department), 4),
            "urgent": prf(y_urg, dec.urgent.to_numpy()),
        },
        "auto_only": {
            "n": int(auto.sum()), "coverage_pct": round(100 * auto.mean(), 1),
            "department_accuracy": round(accuracy_score(y_dept[auto], dec.department[auto]), 4) if auto.any() else None,
            "urgent": prf(y_urg[auto], dec.urgent.to_numpy()[auto]) if auto.any() else None,
        },
        "review": {
            "n": int((~auto).sum()),
            "urgent_true_among_review": int(y_urg[~auto].sum()),
            "dept_errors_sent_to_review": int(((dec.department.to_numpy() != y_dept) & ~auto).sum()),
            "missed_urgent_sent_to_review": int(((dec.urgent.to_numpy() == 0) & (y_urg == 1) & ~auto).sum()),
            "reason_counts": {REASONS_AR[k]: int(dec.review_reasons.str.contains(k).sum()) for k in REASONS_AR},
        },
        "cost": pol_cost,
    }

    out_dev = dv[["report_id", "text", "department", "urgent"]].rename(
        columns={"department": "true_department", "urgent": "true_urgent"}).join(dec)
    out_dev["rule_groups"] = scores["rule_groups"].to_numpy()
    out_dev["novelty_similarity"] = scores["novelty_sim"].round(4).to_numpy()
    out_dev["template_seen_in_train"] = dv_seen
    out_dev["dept_error"] = out_dev.true_department != out_dev.department
    out_dev["missed_urgent"] = (out_dev.true_urgent == 1) & (out_dev.urgent == 0)
    out_dev["false_alarm"] = (out_dev.true_urgent == 0) & (out_dev.urgent == 1)
    out_dev.to_csv(REPORTS_DIR / "dev_predictions.csv", index=False)

    # ---------------- حفظ السياسة وتجميد النموذج ----------------
    policy_dict = {**pol.to_dict(),
                   "cost_weights_assumed": {"fn_urgent": COST_FN_URGENT, "fp_urgent": COST_FP_URGENT,
                                            "wrong_department": COST_WRONG_DEPT, "review": COST_REVIEW},
                   "chosen_on": "dev", "note": "الأوزان افتراضية؛ ملف المشروع لا يحدد أوزان تكلفة."}
    (MODELS_DIR / "policy.json").write_text(json.dumps(policy_dict, ensure_ascii=False, indent=2), encoding="utf-8")
    manifest = write_manifest(MODELS_DIR, extra={"note": "تجميد بعد اختيار العتبات على dev وقبل قراءة test للتنبؤ"})

    metrics = {
        "disclaimer": "مشروع تعليمي؛ ليس أداة حقيقية لقرارات الطوارئ. أرقام dev بعد اختيار العتبات ليست قياسًا مستقلًا.",
        "training": meta,
        "dev_size": int(len(dv)), "dev_urgent": int(y_urg.sum()),
        "dev_rows_with_seen_template": int(dv_seen.sum()),
        "department": {"models": dept, "per_class_selected": per_class},
        "urgency_before_threshold": {"ranking": urg_rank, "classifiers": urg},
        "urgency_threshold": {"chosen_threshold_fn10": t_star, "chosen_by_fn_weight": chosen_t,
                              "tie_break": "الوسيط بين العتبات المتعادلة في التكلفة",
                              "independence_check": independent,
                              "dev_hybrid_at_chosen": prf(y_urg, ((p >= t_star) | rule).astype(int))},
        "routing_policy": {**pol.to_dict(), "cost_on_dev": pol_cost},
        "final_dev_with_policy": final,
        "cost_weights_assumed": policy_dict["cost_weights_assumed"],
        "manifest": manifest,
    }
    (REPORTS_DIR / "metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
    (REPORTS_DIR / "evaluation.md").write_text(render(metrics, tt, coverage_table, sens_df, out_dev), encoding="utf-8")
    return metrics


def render(m, tt, cov, sens, out_dev) -> str:
    d, u, th, fin = m["department"], m["urgency_before_threshold"], m["urgency_threshold"], m["final_dev_with_policy"]
    tr = m["training"]
    L = ["# تقييم «بلاغات المدينة» على dev", "",
         "> " + m["disclaimer"], "",
         "## اختيار النموذج (train فقط)", "",
         f"- قسم: `{tr['selected_department_model']['name']}` — macro-F1 في التحقق المجمّع حسب القالب = {tr['selected_department_model']['grouped_cv_macro_f1']} (والعشوائي = {tr['selected_department_model']['random_cv_macro_f1']}).",
         f"- استعجال: `{tr['selected_urgency_model']['name']}` — AP المجمّع = {tr['selected_urgency_model']['grouped_cv_ap']}، AUC = {tr['selected_urgency_model']['grouped_cv_auc']} (والعشوائي AP = {tr['selected_urgency_model']['random_cv_ap']}).",
         "- الفرق الكبير بين التحقق العشوائي (≈1.0) والمجمّع يبيّن أن البيانات قوالب متكررة: النموذج يحفظ القوالب بسهولة، ويضعف كثيرًا أمام نوع شكوى جديد كليًا.",
         "- الميزات الحرفية وحدها تفوقت على (حرفية + كلمية) في التحقق المجمّع، فاختيرت وفق القاعدة المعلنة مسبقًا.",
         "", "## القسم على dev", "",
         "| النموذج | macro-F1 | الدقة | macro-F1 (قوالب مألوفة) | الدقة (قوالب جديدة) |", "|---|---|---|---|---|"]
    for k, v in d["models"].items():
        L.append(f"| {k} | {v['macro_f1']} | {v['accuracy']} | {v['macro_f1_seen_templates']} | {v['accuracy_unseen_templates']} |")
    L += ["", "| القسم | Precision | Recall | F1 | العدد |", "|---|---|---|---|---|"]
    for r in d["per_class_selected"]:
        L.append(f"| {r['department']} | {r['precision']} | {r['recall']} | {r['f1']} | {r['support']} |")
    L += ["", "## الاستعجال على dev (قبل اختيار العتبة)", "",
          f"- ترتيب النموذج: AP = {u['ranking']['average_precision']}، ROC-AUC = {u['ranking']['roc_auc']}.", "",
          "| المصنّف | Precision | Recall | F1 | FN | FP | تكلفة (FN×10 + FP) |", "|---|---|---|---|---|---|---|"]
    for k, v in u["classifiers"].items():
        L.append(f"| {k} | {v['precision']} | {v['recall']} | {v['f1']} | {v['fn']} | {v['fp']} | {v['cost_fn10']} |")
    L += ["", "## جدول التكلفة حسب العتبة (هجين: نموذج ≥ العتبة أو قاعدة خطر)", "",
          "> الأوزان **افتراضية** (ملف المشروع لا يحددها): تمرير عاجل كغير عاجل = 10، إنذار خاطئ = 1. الأعمدة 5 و20 لتحليل الحساسية.", "",
          "| العتبة | مُعلَّم عاجل | TP | FP | FN | Precision | Recall | F1 | تكلفة FN×5 | تكلفة FN×10 | تكلفة FN×20 |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    for _, r in tt[tt["mode"] == "hybrid"].iterrows():
        mark = " ◀" if abs(r.threshold - th["chosen_threshold_fn10"]) < 1e-9 else ""
        L.append(f"| {r.threshold}{mark} | {r.flagged_urgent} | {r.tp} | {r.fp} | {r.fn} | {r.precision} | {r.recall} | {r.f1} | {r.cost_fn5} | {r.cost_fn10} | {r.cost_fn20} |")
    ic = th["independence_check"]
    L += ["", f"- **العتبة المختارة (FN×10): {th['chosen_threshold_fn10']}** — {th['tie_break']}. حسب وزن FN: {th['chosen_by_fn_weight']}.",
          f"- فحص استقلالية جزئي: عتبة مختارة من تنبؤات OOF على train فقط = {ic['threshold_from_train_oof']} ← على dev: النموذج وحده Recall = {ic['dev_model_only']['recall']}، Precision = {ic['dev_model_only']['precision']}؛ الهجين Recall = {ic['dev_hybrid']['recall']}، Precision = {ic['dev_hybrid']['precision']}.",
          "", "## التغطية مقابل التكلفة (أخطاء البلاغات التلقائية + كلفة المراجعة)", "",
          "> افتراضات: خطأ قسم تلقائي = 2، مراجعة موظف = 0.5 لكل بلاغ، والموظف يصحح كل ما يراجعه (افتراض متفائل).", "",
          "| السياسة | تلقائي | مراجعة | التغطية% | عاجل فائت (تلقائي) | إنذار خاطئ (تلقائي) | قسم خاطئ (تلقائي) | التكلفة عند العتبة | أسوأ تكلفة (العتبة ±خطوة) |",
          "|---|---|---|---|---|---|---|---|---|"]
    for _, r in cov.iterrows():
        L.append(f"| {r.policy} | {r.auto} | {r.review} | {r.coverage_pct} | {r.auto_fn_urgent} | {r.auto_fp_urgent} | {r.auto_wrong_dept} | {r.cost} | {r.robust_cost} |")
    pol = m["routing_policy"]
    L += ["", "- معيار الاختيار: أقل «أسوأ تكلفة» عبر عتبة الاستعجال وجارتيها في الشبكة، لأن العتبة نفسها مقدّرة من 124 بلاغًا؛ هذا يرفض سياسات تنجح على dev بفارق ضئيل جدًا عن العتبة.",
          "- عند التعادل في هذا المعيار نفضّل الأمان (عاجل فائت أقل ثم أخطاء تلقائية أقل) قبل التغطية. ملاحظة شفافية: هذا الترتيب حُدد بعد أن ظهر تعادل بين سياسة «ثقة القسم ≥ 0.3» وسياسة «كشف غير المألوف»؛ لو قُدّمت التغطية لاختيرت الأولى (السطر «أقل تكلفة عند العتبة فقط»).",
          f"- **السياسة المختارة**: عتبة الاستعجال {pol['urgent_threshold']}؛ مراجعة إذا كانت ثقة القسم < {pol['dept_conf_threshold']}، أو |احتمال الاستعجال − العتبة| < {pol['gray_band']}، أو التشابه مع التدريب < {pol['novelty_sim_threshold']}، أو وُجد تعارض قاعدة/نموذج، أو حروف لاتينية، أو «خارج الاختصاص» مع عاجل.",
          "", "## تحليل الحساسية (إعادة اختيار العتبة والسياسة لكل مجموعة أوزان)", "",
          "| وزن FN | وزن المراجعة | وزن خطأ القسم | العتبة المختارة | ثقة القسم | النطاق الرمادي | التشابه | التغطية% | تكلفة الاختيار المتين | أقل تكلفة ممكنة | تكلفة سياستنا | ندم سياستنا |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for _, r in sens.iterrows():
        L.append(f"| {r.w_fn} | {r.w_review} | {r.w_dept} | {r.best_threshold} | {r.best_dept_conf} | {r.best_gray_band} | {r.best_novelty} | {r.best_coverage_pct} | {r.robust_choice_cost} | {r.min_possible_cost} | {r.chosen_policy_cost} | {r.regret_vs_min} |")
    L += ["", f"- أقصى ندم لسياستنا عبر 27 مجموعة أوزان = {sens.regret_vs_min.max()} وحدة، ومتوسطه = {round(sens.regret_vs_min.mean(), 2)}؛ العتبة المختارة تتراوح بين {sens.best_threshold.min()} و{sens.best_threshold.max()}."]
    a, au, rv = fin["all_reports"], fin["auto_only"], fin["review"]
    L += ["", "## أداء السياسة المختارة على dev (ليس قياسًا مستقلًا)", "",
          f"- كل البلاغات: macro-F1 للقسم = {a['department_macro_f1']}، دقة القسم = {a['department_accuracy']}؛ العاجل (التسمية المبدئية): Precision = {a['urgent']['precision']}، Recall = {a['urgent']['recall']}، F1 = {a['urgent']['f1']} (FN = {a['urgent']['fn']}، FP = {a['urgent']['fp']}).",
          f"- التلقائي فقط: {au['n']} بلاغًا ({au['coverage_pct']}%)، دقة القسم = {au['department_accuracy']}، عاجل فائت = {au['urgent']['fn'] if au['urgent'] else 0}، إنذار خاطئ = {au['urgent']['fp'] if au['urgent'] else 0}.",
          f"- إلى الموظف: {rv['n']} بلاغًا، منها {rv['urgent_true_among_review']} عاجل فعلًا، و{rv['dept_errors_sent_to_review']} خطأ قسم، و{rv['missed_urgent_sent_to_review']} عاجل وسمه النظام مبدئيًا غير عاجل.",
          "- أسباب المراجعة: " + "، ".join(f"{k}: {v}" for k, v in rv["reason_counts"].items() if v) + ".",
          "", "## أخطاء dev للمراجعة اليدوية", ""]
    err = out_dev[out_dev.dept_error | out_dev.missed_urgent | out_dev.false_alarm]
    L += ["| المعرف | النص | القسم الحقيقي | المتوقع | عاجل حقيقي | متوقع | المسار | قالب مألوف |", "|---|---|---|---|---|---|---|---|"]
    for _, r in err.iterrows():
        L.append(f"| {r.report_id} | {r.text} | {r.true_department} | {r.department} | {r.true_urgent} | {r.urgent} | {r.route} | {'نعم' if r.template_seen_in_train else 'لا'} |")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    res = run()
    print(json.dumps({k: res[k] for k in ["department", "urgency_threshold", "routing_policy", "final_dev_with_policy"]},
                     ensure_ascii=False, indent=1)[:6000])
