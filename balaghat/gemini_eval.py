"""تقييم Gemini ومحرك القرار، واختيار عتبة الثقة.

الفصل بين البيانات:
1. التحقق (validation): عينة ثابتة من reports_train.csv. عند تحليل كل بلاغ تُستبعد كل أمثلة قالبه
   من الأمثلة المرسلة مع الطلب، فلا يرى Gemini نسخة من البلاغ نفسه. منها وحدها تُختار العتبة.
2. الاختبار (test): ملف reports_dev.csv كاملًا (124 بلاغًا)، يُقاس مرة واحدة بالعتبة المجمّدة.
3. ملف التسليم لا يُقرأ هنا إطلاقًا (راجع gemini_submit.py).

التشغيل:
    python -m balaghat.gemini_eval --estimate     عدد الطلبات اللازمة دون إرسال شيء
    python -m balaghat.gemini_eval                التحقق ثم اختيار العتبة ثم الاختبار
إن توقف التشغيل بسبب الحصة فأعد الأمر نفسه لاحقًا: الردود السابقة محفوظة ولا تتكرر طلباتها.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, precision_recall_fscore_support

from .ai.errors import GeminiError
from .ai.prompts import PROMPT_VERSION
from .ai.service import GeminiService
from .config import DEPARTMENTS, REPORTS_DIR, ROUTE_AUTO
from .data import load_labeled
from .engine import REASONS_AR, EnginePolicy, decide
from .settings import GEMINI_POLICY_PATH, CostMatrix, policy_mismatch

OUT_DIR = REPORTS_DIR / "gemini"
THRESHOLDS = [round(x, 2) for x in np.arange(0.50, 0.90, 0.05)] + [round(x, 2) for x in np.arange(0.90, 1.001, 0.01)]
ROWS_PER_CELL = 2     # بلاغان لكل (قالب × عاجل/غير عاجل) في عينة التحقق


class EvaluationIncomplete(RuntimeError):
    """توقف التشغيل قبل اكتمال القسم. لا تُكتب أي مقاييس جزئية."""


def validation_sample(train: pd.DataFrame, template: Callable[[str], str]) -> pd.DataFrame:
    """عينة ثابتة تغطي كل قوالب التدريب وكل حالات الاستعجال فيها، بلا نصوص مكررة."""
    t = train.assign(template=train["text"].map(template)).sort_values("report_id").drop_duplicates("text")
    return t.groupby(["template", "urgent"], sort=True).head(ROWS_PER_CELL).sort_values("report_id").reset_index(drop=True)


# --------------------------------------------------------------------------- جمع التنبؤات
def _row(report, result, policy: EnginePolicy, district: str) -> dict:
    a = result.analysis
    d = decide(a, text=report.text, policy=policy, district=district)
    others = [r for r in d.reasons if r != "low_confidence"]
    return {
        "report_id": report.report_id, "text": report.text,
        "true_department": getattr(report, "department", ""), "true_urgent": getattr(report, "urgent", -1),
        "department": a.department, "alternative_department": a.alternative_department, "urgency": d.urgency,
        "gemini_urgency": a.urgency, "department_confidence": a.department_confidence,
        "urgency_confidence": a.urgency_confidence, "confidence_signal": d.confidence_signal,
        "recommendation": a.recommendation, "other_reasons": "|".join(others),
        "detected_problem": a.detected_problem, "department_reason": a.department_reason, "urgency_reason": a.urgency_reason,
    }


def collect(service: GeminiService, rows: pd.DataFrame, *, hide_own_template: bool, review_out_of_scope: bool = True,
            progress: Callable[[int, int, bool], None] | None = None) -> pd.DataFrame:
    """يحلل كل الصفوف. أي فشل يوقف التشغيل بدل كتابة نتائج ناقصة."""
    policy = EnginePolicy(0.0, review_out_of_scope)   # العتبة تُطبَّق لاحقًا على إشارة الثقة المحفوظة
    out = []
    for i, r in enumerate(rows.itertuples(), 1):
        district = r.district if isinstance(r.district, str) else ""
        exclude = {service.retriever.template(r.text)} if hide_own_template else ()
        try:
            result = service.analyze(r.text, district=district, exclude_templates=exclude, batch=True)
        except GeminiError as exc:
            raise EvaluationIncomplete(
                f"توقف عند البلاغ {i} من {len(rows)}. {exc.message_ar()} الردود السابقة محفوظة؛ أعد الأمر نفسه للمتابعة.") from exc
        out.append(_row(r, result, policy, district))
        if progress:
            progress(i, len(rows), result.cached)
    return pd.DataFrame(out)


# --------------------------------------------------------------------------- القرار والتكلفة
def routing_at(pred: pd.DataFrame, threshold: float) -> np.ndarray:
    """True = معالجة آلية: لا مانع من أي بوابة أخرى، وإشارة الثقة تبلغ العتبة."""
    clean = pred["other_reasons"].fillna("").astype(str).eq("").to_numpy()
    return clean & (pred["confidence_signal"].to_numpy(dtype=float) >= threshold)


def decision_costs(pred: pd.DataFrame, threshold: float, costs: CostMatrix) -> dict:
    auto = routing_at(pred, threshold)
    wrong = (pred["department"] != pred["true_department"]).to_numpy()
    truth = pred["true_urgent"].to_numpy(dtype=int) == 1
    flagged = pred["urgency"].isin(["urgent", "uncertain"]).to_numpy()
    false_up = (pred["urgency"] == "urgent").to_numpy() & ~truth
    n = len(pred)
    missed, wrong_auto, bad_auto = int((auto & truth).sum()), int((auto & wrong).sum()), int((auto & (truth | wrong)).sum())
    cost = (costs.missed_urgent * missed + costs.wrong_department * wrong_auto
            + costs.false_escalation * int(false_up.sum()) + costs.human_review * int((~auto).sum()))
    return {
        "threshold": threshold, "auto": int(auto.sum()), "review": int((~auto).sum()),
        "automation_coverage": round(float(auto.mean()), 4), "human_review_rate": round(float((~auto).mean()), 4),
        "correct_auto": int(auto.sum()) - bad_auto, "incorrect_auto": bad_auto,
        "missed_urgent_auto": missed, "wrong_department_auto": wrong_auto, "false_escalations": int(false_up.sum()),
        "urgent_recall": round(float((flagged & truth).sum() / max(truth.sum(), 1)), 4),
        "urgent_sent_to_human": round(float((~auto & truth).sum() / max(truth.sum(), 1)), 4),
        "department_errors": int(wrong.sum()), "cost": round(float(cost), 2), "cost_per_report": round(float(cost) / max(n, 1), 3),
    }


def threshold_table(pred: pd.DataFrame, costs: CostMatrix, thresholds=THRESHOLDS) -> pd.DataFrame:
    return pd.DataFrame([decision_costs(pred, t, costs) for t in thresholds])


def choose_threshold(table: pd.DataFrame) -> float:
    """أقل عدد بلاغات عاجلة عولجت آليًا، ثم أقل تكلفة. عند التعادل تُؤخذ العتبة الوسطى الأعلى (الأكثر حذرًا)."""
    safest = table[table["missed_urgent_auto"] == table["missed_urgent_auto"].min()]
    tied = sorted(safest[safest["cost"] <= safest["cost"].min() + 1e-9]["threshold"])
    return float(tied[len(tied) // 2])


# --------------------------------------------------------------------------- المقاييس
def _binary(y: np.ndarray, p: np.ndarray) -> dict:
    tn, fp, fn, tp = confusion_matrix(y, p, labels=[0, 1]).ravel()
    P, R, F, _ = precision_recall_fscore_support(y, p, average="binary", zero_division=0)
    return {"precision": round(float(P), 4), "recall": round(float(R), 4), "f1": round(float(F), 4),
            "tp": int(tp), "fp": int(fp), "fn": int(fn), "tn": int(tn)}


def classification_metrics(pred: pd.DataFrame) -> dict:
    y, p = pred["true_department"], pred["department"]
    P, R, F, S = precision_recall_fscore_support(y, p, labels=DEPARTMENTS, zero_division=0)
    truth = pred["true_urgent"].to_numpy(dtype=int)
    bins = []
    correct = (y == p).to_numpy()
    conf = pred["department_confidence"].to_numpy(dtype=float)
    for lo, hi in ((0, .6), (.6, .8), (.8, .9), (.9, .95), (.95, 1.0001)):
        m = (conf >= lo) & (conf < hi)
        if m.any():
            bins.append({"range": f"{lo:.2f}–{min(hi, 1):.2f}", "n": int(m.sum()), "observed_accuracy": round(float(correct[m].mean()), 4)})
    return {
        "n": len(pred),
        "department": {
            "accuracy": round(float(accuracy_score(y, p)), 4),
            "macro_f1": round(float(f1_score(y, p, labels=DEPARTMENTS, average="macro", zero_division=0)), 4),
            "per_class": [{"department": d, "precision": round(float(a), 4), "recall": round(float(b), 4), "f1": round(float(c), 4),
                           "support": int(s)} for d, a, b, c, s in zip(DEPARTMENTS, P, R, F, S)],
            "confusion": confusion_matrix(y, p, labels=DEPARTMENTS).tolist(),
        },
        # «غير محسوم» يُحسب عاجلًا لأنه يذهب لموظف بأولوية مرتفعة
        "urgency": {
            "urgent_or_uncertain": _binary(truth, pred["urgency"].isin(["urgent", "uncertain"]).to_numpy(dtype=int)),
            "urgent_only": _binary(truth, (pred["urgency"] == "urgent").to_numpy(dtype=int)),
            "uncertain_count": int((pred["urgency"] == "uncertain").sum()),
        },
        "confidence_bins": bins,
        "gate_counts": {REASONS_AR[k]: int(pred["other_reasons"].fillna("").str.split("|").map(lambda x: k in x).sum())
                        for k in REASONS_AR if k not in ("low_confidence", "analysis_failed")},
    }


# --------------------------------------------------------------------------- التشغيل
def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _meta(service: GeminiService) -> dict:
    return {"model": service.client.config.model, "thinking_level": service.client.config.thinking_level,
            "prompt_version": PROMPT_VERSION, "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")}


def run_validation(service: GeminiService, costs: CostMatrix, *, out_dir: Path = OUT_DIR, policy_path: Path = GEMINI_POLICY_PATH,
                   review_out_of_scope: bool = True, progress=None, sample: pd.DataFrame | None = None) -> dict:
    sample = validation_sample(load_labeled("train"), service.retriever.template) if sample is None else sample
    pred = collect(service, sample, hide_own_template=True, review_out_of_scope=review_out_of_scope, progress=progress)
    table = threshold_table(pred, costs)
    threshold = choose_threshold(table)
    out_dir.mkdir(parents=True, exist_ok=True)
    pred.to_csv(out_dir / "validation_predictions.csv", index=False, encoding="utf-8-sig")
    table.to_csv(out_dir / "validation_thresholds.csv", index=False)
    result = {**_meta(service), "split": "validation", "source": "reports_train.csv، مع استبعاد قالب كل بلاغ من أمثلته",
              "costs_assumed": costs.model_dump(), "chosen_threshold": threshold,
              "at_threshold": decision_costs(pred, threshold, costs), **classification_metrics(pred)}
    _write_json(out_dir / "validation_metrics.json", result)
    _write_json(policy_path, {**_meta(service), "confidence_threshold": threshold, "review_out_of_scope": review_out_of_scope,
                              "chosen_on": "validation", "validation_n": len(pred), "costs_assumed": costs.model_dump(),
                              "note": "الأوزان افتراضية. إشارة الثقة من Gemini ليست احتمالًا معايرًا."})
    (out_dir / "test_metrics.json").unlink(missing_ok=True)   # عتبة جديدة تُبطل أي نتيجة اختبار سابقة
    return result


def run_test(service: GeminiService, *, out_dir: Path = OUT_DIR, policy_path: Path = GEMINI_POLICY_PATH, progress=None,
             rows: pd.DataFrame | None = None) -> dict:
    policy = json.loads(Path(policy_path).read_text(encoding="utf-8"))
    config = service.client.config
    if stale := policy_mismatch(policy, model=config.model, thinking_level=config.thinking_level):
        raise RuntimeError(f"{stale}. أعد تشغيل التحقق بالإعداد الحالي أولًا.")
    costs, threshold = CostMatrix(**policy["costs_assumed"]), float(policy["confidence_threshold"])
    rows = load_labeled("dev") if rows is None else rows
    pred = collect(service, rows, hide_own_template=False, review_out_of_scope=policy["review_out_of_scope"], progress=progress)
    pred["route"] = np.where(routing_at(pred, threshold), ROUTE_AUTO, "human_review")
    out_dir.mkdir(parents=True, exist_ok=True)
    pred.to_csv(out_dir / "test_predictions.csv", index=False, encoding="utf-8-sig")
    result = {**_meta(service), "split": "test", "source": "reports_dev.csv كاملًا، ولم يُستخدم في اختيار العتبة",
              "costs_assumed": costs.model_dump(), "chosen_threshold": threshold,
              "at_threshold": decision_costs(pred, threshold, costs), **classification_metrics(pred)}
    _write_json(out_dir / "test_metrics.json", result)
    return result


def load_results(out_dir: Path = OUT_DIR) -> dict:
    """يقرأ النتائج المحفوظة فقط. القسم الذي لم يُشغّل يعود None."""
    def js(name: str):
        try:
            return json.loads((out_dir / name).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
    try:
        pred = pd.read_csv(out_dir / "validation_predictions.csv", encoding="utf-8-sig")
        pred["other_reasons"] = pred["other_reasons"].fillna("")
    except (OSError, ValueError):
        pred = None
    return {"validation": js("validation_metrics.json"), "test": js("test_metrics.json"), "validation_predictions": pred}


def _progress(label: str):
    def show(i: int, n: int, cached: bool) -> None:
        print(f"\r{label}: {i}/{n}{'  (محفوظ)' if cached else '          '}", end="\n" if i == n else "", flush=True)
    return show


def _summary(r: dict) -> str:
    d, u, t = r["department"], r["urgency"]["urgent_or_uncertain"], r["at_threshold"]
    return (f"  دقة القسم {d['accuracy']:.3f} | macro-F1 {d['macro_f1']:.3f}\n"
            f"  العاجل: Recall {u['recall']:.3f} | Precision {u['precision']:.3f} | F1 {u['f1']:.3f}\n"
            f"  العتبة {r['chosen_threshold']:.2f}: تلقائي {t['auto']} من {r['n']}، خطأ آلي {t['incorrect_auto']}، "
            f"عاجل عولج آليًا {t['missed_urgent_auto']}، التكلفة {t['cost']}")


def main(argv: list[str] | None = None) -> int:
    from .workflow import ComplaintDesk
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")       # نافذة PowerShell لا تستخدم UTF-8 دائمًا
    ap = argparse.ArgumentParser(description="تقييم Gemini واختيار عتبة الثقة")
    ap.add_argument("--step", choices=["all", "validation", "test"], default="all")
    ap.add_argument("--estimate", action="store_true", help="اعرض عدد الطلبات فقط")
    args = ap.parse_args(argv)
    desk = ComplaintDesk()
    sample = validation_sample(load_labeled("train"), desk.service.retriever.template)
    n_dev = load_labeled("dev")["text"].nunique()
    if args.estimate:
        print(f"التحقق: {len(sample)} طلبًا | الاختبار: نحو {n_dev} | التسليم: نحو 150 | النموذج: {desk.model}")
        print(f"حد الدقيقة المضبوط {desk.config.requests_per_minute}، وحد اليوم {desk.config.daily_request_limit}.")
        return 0
    try:
        if args.step in ("all", "validation"):
            r = run_validation(desk.service, desk.settings.costs, review_out_of_scope=desk.settings.review_out_of_scope,
                               progress=_progress("التحقق"), sample=sample)
            print(_summary(r))
        if args.step in ("all", "test"):
            print(_summary(run_test(desk.service, progress=_progress("الاختبار"))))
    except (EvaluationIncomplete, RuntimeError, FileNotFoundError) as exc:
        print(f"\n{exc}", file=sys.stderr)
        return 1
    print(f"حُفظت النتائج في {OUT_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
