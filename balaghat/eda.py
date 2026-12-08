"""استكشاف البيانات: التكرارات، التداخل بين الملفات، توزيع الأقسام والاستعجال، وإشارات الخطر.

ملف التسليم (test) يُوصف هنا وصفًا إحصائيًا فقط (أعداد، تكرارات، تداخل نصوص)؛
لا يُستخدم أي شيء منه في التدريب أو اختيار الميزات أو العتبات.
"""
from __future__ import annotations

import json

import pandas as pd

from .config import DEPARTMENTS, REPORTS_DIR
from .data import load_labeled, load_unlabeled_test
from .rules import RISK_RULES, match_rules, mine_risk_terms
from .text import ESCALATION_PHRASES, TONE_PHRASES, core_template, has_latin, normalize_arabic


def _pct(x: float) -> float:
    return round(100.0 * float(x), 1)


def run() -> dict:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    tr, dv, te = load_labeled("train"), load_labeled("dev"), load_unlabeled_test()
    districts = sorted(tr["district"].dropna().unique())
    splits = {"train": tr, "dev": dv, "test": te}
    for df in splits.values():
        df["norm"] = df["text"].map(normalize_arabic)
        df["core"] = df["text"].map(lambda t: core_template(t, districts))

    out: dict = {"sizes": {k: len(v) for k, v in splits.items()}}

    # --- جودة البيانات والتكرارات ---
    q = {}
    for k, df in splits.items():
        dup_exact = df["text"].duplicated(keep=False)
        dup_norm = df["norm"].duplicated(keep=False)
        mentioned = df["district"].isna() & df["text"].map(
            lambda t: any(d in str(t) for d in districts))
        q[k] = {
            "rows": len(df),
            "missing_district": int(df["district"].isna().sum()),
            "missing_district_but_named_in_text": int(mentioned.sum()),
            "rows_in_exact_duplicate_groups": int(dup_exact.sum()),
            "extra_exact_duplicates": int(df["text"].duplicated().sum()),
            "extra_normalized_duplicates": int(df["norm"].duplicated().sum()),
            "texts_with_latin_letters": int(df["text"].map(has_latin).sum()),
            "date_min": str(df["datetime"].min()), "date_max": str(df["datetime"].max()),
            "median_chars": float(df["text"].str.len().median()),
            "unique_core_templates": int(df["core"].nunique()),
        }
        if "department" in df:
            g = df.groupby("norm").agg(d=("department", "nunique"), u=("urgent", "nunique"))
            q[k]["duplicate_groups_with_label_conflict"] = int(((g.d > 1) | (g.u > 1)).sum())
    out["quality"] = q

    # --- التداخل بين الملفات ---
    sets = {k: set(v["norm"]) for k, v in splits.items()}
    cores = {k: set(v["core"]) for k, v in splits.items()}
    out["overlap"] = {
        "exact_normalized_text": {
            "train∩dev": len(sets["train"] & sets["dev"]),
            "train∩test": len(sets["train"] & sets["test"]),
            "dev∩test": len(sets["dev"] & sets["test"]),
        },
        "rows_whose_core_template_seen_in_train": {
            k: {"rows": int(splits[k]["core"].isin(cores["train"]).sum()),
                "pct": _pct(splits[k]["core"].isin(cores["train"]).mean())}
            for k in ["dev", "test"]
        },
        "unseen_core_templates": {
            "dev": int(len(cores["dev"] - cores["train"])),
            "test": int(len(cores["test"] - cores["train"])),
        },
        "report_id_overlap": {
            "train∩dev": len(set(tr.report_id) & set(dv.report_id)),
            "train∩test": len(set(tr.report_id) & set(te.report_id)),
            "dev∩test": len(set(dv.report_id) & set(te.report_id)),
        },
    }
    out["dev_unseen_templates"] = sorted(cores["dev"] - cores["train"])

    # --- توزيع الأقسام والاستعجال ---
    dist = {}
    for k in ["train", "dev"]:
        df = splits[k]
        rows = []
        for d in DEPARTMENTS:
            s = df[df.department == d]
            rows.append({"department": d, "n": int(len(s)), "share_pct": _pct(len(s) / len(df)),
                         "urgent_n": int(s.urgent.sum()),
                         "urgent_rate_pct": _pct(s.urgent.mean()) if len(s) else 0.0})
        dist[k] = {"by_department": rows, "urgent_n": int(df.urgent.sum()),
                   "urgent_rate_pct": _pct(df.urgent.mean())}
    out["distribution"] = dist

    # --- إشارات الخطر: عبارات التصعيد مقابل عبارات النبرة ---
    sig = []
    for kind, phrases in [("تصعيد (وصف ضرر)", ESCALATION_PHRASES), ("نبرة/استعجال لفظي", TONE_PHRASES)]:
        for p in phrases:
            row = {"phrase": p, "kind": kind}
            for k in ["train", "dev"]:
                df = splits[k]
                m = df["norm"].str.contains(p, regex=False)
                row[f"{k}_n"] = int(m.sum())
                row[f"{k}_urgent_rate_pct"] = _pct(df.urgent[m].mean()) if m.any() else None
            sig.append(row)
    for emo in ["😡", "🙏"]:
        row = {"phrase": emo, "kind": "نبرة/استعجال لفظي"}
        for k in ["train", "dev"]:
            df = splits[k]
            m = df["text"].str.contains(emo, regex=False)
            row[f"{k}_n"] = int(m.sum())
            row[f"{k}_urgent_rate_pct"] = _pct(df.urgent[m].mean()) if m.any() else None
        sig.append(row)
    out["phrase_signals"] = sig

    meta = {}
    for col in ["has_photo", "channel"]:
        g = tr.groupby(col).urgent.agg(["mean", "size"])
        meta[col] = {str(i): {"n": int(r["size"]), "urgent_rate_pct": _pct(r["mean"])} for i, r in g.iterrows()}
    out["metadata_vs_urgency_train"] = meta

    # قوالب التدريب ونسبة استعجالها
    tpl = (tr.groupby("core").agg(n=("urgent", "size"), urgent_rate=("urgent", "mean"),
                                  department=("department", "first"))
           .reset_index().sort_values(["urgent_rate", "n"], ascending=[False, False]))
    always = tpl[tpl.urgent_rate == 1.0]
    mixed = tpl[(tpl.urgent_rate > 0) & (tpl.urgent_rate < 1)]
    out["templates_train"] = {
        "always_urgent": always[["core", "department", "n"]].to_dict("records"),
        "mixed": mixed[["core", "department", "n", "urgent_rate"]].round(2).to_dict("records"),
        "n_templates": int(len(tpl)),
    }
    # هل الاستعجال في القوالب المختلطة يفسَّر بعبارات التصعيد؟
    mixed_rows = tr[tr["core"].isin(set(mixed["core"]))]
    esc = mixed_rows["norm"].map(lambda t: any(p in t for p in ESCALATION_PHRASES))
    out["mixed_templates_explained_by_escalation"] = {
        "rows": int(len(mixed_rows)),
        "urgent_with_escalation": int((mixed_rows.urgent.astype(bool) & esc).sum()),
        "urgent_without_escalation": int((mixed_rows.urgent.astype(bool) & ~esc).sum()),
        "nonurgent_with_escalation": int((~mixed_rows.urgent.astype(bool) & esc).sum()),
    }

    mined = mine_risk_terms(tr)
    out["mined_risk_terms_train"] = {"n_terms": int(len(mined)), "top": mined.head(40).to_dict("records")}
    out["curated_rules"] = RISK_RULES
    rule_cov = {}
    for k in ["train", "dev"]:
        fired = splits[k]["text"].map(lambda t: match_rules(t).fired)
        rule_cov[k] = {"fired": int(fired.sum()), "precision_pct": _pct(splits[k].urgent[fired].mean()),
                       "recall_pct": _pct(fired[splits[k].urgent == 1].mean())}
    out["rule_coverage"] = rule_cov

    (REPORTS_DIR / "eda.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    (REPORTS_DIR / "eda.md").write_text(render_markdown(out), encoding="utf-8")
    return out


def render_markdown(o: dict) -> str:
    q, ov = o["quality"], o["overlap"]
    L = ["# استكشاف بيانات «بلاغات المدينة»", "",
         "> ملف التسليم (test) غير معنون ويُوصف هنا إحصائيًا فقط؛ لم يُستخدم في أي قرار نمذجة.", "",
         "## الأحجام والجودة", "",
         "| الملف | الصفوف | حي مفقود | حي مفقود لكنه مذكور في النص | تكرارات نصية حرفية زائدة | تكرارات بعد التطبيع | نصوص بحروف لاتينية | قوالب شكوى فريدة |",
         "|---|---|---|---|---|---|---|---|"]
    for k in ["train", "dev", "test"]:
        r = q[k]
        L.append(f"| {k} | {r['rows']} | {r['missing_district']} | {r['missing_district_but_named_in_text']} | "
                 f"{r['extra_exact_duplicates']} | {r['extra_normalized_duplicates']} | {r['texts_with_latin_letters']} | {r['unique_core_templates']} |")
    L += ["", f"- مجموعات مكررة بتسميات متعارضة: train = {q['train']['duplicate_groups_with_label_conflict']}، dev = {q['dev']['duplicate_groups_with_label_conflict']}.",
          f"- الفترة الزمنية: train {q['train']['date_min']} → {q['train']['date_max']}؛ dev {q['dev']['date_min']} → {q['dev']['date_max']}؛ test {q['test']['date_min']} → {q['test']['date_max']} (الملفات متزامنة، فالتقسيم ليس زمنيًا).",
          "", "## التداخل بين الملفات", "",
          f"- نصوص متطابقة بعد التطبيع: train∩dev = {ov['exact_normalized_text']['train∩dev']}، train∩test = {ov['exact_normalized_text']['train∩test']}، dev∩test = {ov['exact_normalized_text']['dev∩test']}.",
          f"- لا تداخل في المعرّفات: {ov['report_id_overlap']}.",
          f"- البلاغات مبنية من «قوالب»: تحية + لبّ الشكوى + موقع + مدة + نبرة + (أحيانًا) عبارة تصعيد. عدد قوالب لبّ الشكوى في التدريب = {o['templates_train']['n_templates']}.",
          f"- صفوف dev التي قالبها ظهر في التدريب: {ov['rows_whose_core_template_seen_in_train']['dev']['rows']} ({ov['rows_whose_core_template_seen_in_train']['dev']['pct']}%)؛ قوالب جديدة في dev = {ov['unseen_core_templates']['dev']}.",
          f"- صفوف test التي قالبها ظهر في التدريب: {ov['rows_whose_core_template_seen_in_train']['test']['rows']} ({ov['rows_whose_core_template_seen_in_train']['test']['pct']}%)؛ قوالب جديدة في test = {ov['unseen_core_templates']['test']} (منها نصوص إنجليزية/مختلطة).",
          "", "## توزيع الأقسام والاستعجال", "",
          "| القسم | train (n) | train عاجل% | dev (n) | dev عاجل% |", "|---|---|---|---|---|"]
    for a, b in zip(o["distribution"]["train"]["by_department"], o["distribution"]["dev"]["by_department"]):
        L.append(f"| {a['department']} | {a['n']} | {a['urgent_rate_pct']} | {b['n']} | {b['urgent_rate_pct']} |")
    L += ["", f"- نسبة العاجل: train {o['distribution']['train']['urgent_rate_pct']}% مقابل dev {o['distribution']['dev']['urgent_rate_pct']}% — **انزياح واضح في النسبة**، لذا لا تُعتمد احتمالات النموذج كاحتمالات معايرة.",
          "", "## وش يميّز البلاغ العاجل؟", "",
          "| العبارة | النوع | train n | train عاجل% | dev n | dev عاجل% |", "|---|---|---|---|---|---|"]
    for s in o["phrase_signals"]:
        L.append(f"| {s['phrase']} | {s['kind']} | {s['train_n']} | {s['train_urgent_rate_pct']} | {s['dev_n']} | {s['dev_urgent_rate_pct']} |")
    me = o["mixed_templates_explained_by_escalation"]
    L += ["", "- **الاستعجال يحدده نوع الخطر المادي وليس نبرة المبلّغ**: عبارات التصعيد التي تصف ضررًا (حادث، خطر على الأطفال والمشاة، انحراف السيارات) عاجلة دائمًا، بينما «بليز بسرعة» و«😡» و«ولا أحد تحرك» قريبة من النسبة العامة.",
          f"- في القوالب المختلطة (أحيانًا عاجلة): {me['urgent_with_escalation']} بلاغًا عاجلًا معه عبارة تصعيد، و{me['urgent_without_escalation']} بلا عبارة تصعيد، و{me['nonurgent_with_escalation']} غير عاجل مع عبارة تصعيد.",
          "- قوالب عاجلة دائمًا في التدريب: " + "، ".join(f"«{r['core']}»" for r in o["templates_train"]["always_urgent"]) + ".",
          f"- البيانات الوصفية (صورة/قناة) لا تفرّق: {json.dumps(o['metadata_vs_urgency_train'], ensure_ascii=False)}.",
          "", "## قواعد الخطر (من التدريب فقط)", "",
          f"- استُخرج من التدريب {o['mined_risk_terms_train']['n_terms']} مصطلحًا بدقة استعجال ≥95% ودعم ≥4، ثم أُبقي يدويًا ما يصف خطرًا ماديًا عامًا:",
          ]
    for g, ph in o["curated_rules"].items():
        L.append(f"  - {g}: {', '.join(ph)}")
    rc = o["rule_coverage"]
    L += [f"- تغطية القواعد: train دقة {rc['train']['precision_pct']}% واستدعاء {rc['train']['recall_pct']}% (متوقعة لأنها مشتقة منه)؛ dev دقة {rc['dev']['precision_pct']}% واستدعاء {rc['dev']['recall_pct']}%.",
          "", "## القيود", "",
          "- البيانات مولّدة من قوالب محدودة ومتكررة؛ أي رقم على dev يقيس غالبًا القدرة على تمييز قوالب مألوفة، لا اللغة الطبيعية الحقيقية.",
          "- dev صغير (124 بلاغًا، 46 عاجلًا)؛ فرق بلاغ واحد يغيّر الاستدعاء بنحو 2 نقطة مئوية.",
          "- نسبة العاجل تختلف بين train وdev، وتوزيع test غير معروف.",
          "- test يحوي قوالب جديدة كثيرة ونصوصًا إنجليزية/مختلطة؛ الأداء عليه غالبًا أقل من dev ولا يمكن قياسه لغياب التسميات.",
          "- قائمة قواعد الخطر نُقّحت يدويًا بواسطة كاتب الكود الذي اطّلع على نصوص dev وtest عند فتح الملفات؛ اشتُقت المصطلحات من التدريب فقط لكن هذا الاطلاع يعني أن تقييم القواعد على dev ليس مستقلًا تمامًا.",
          "- التسميات نفسها اصطناعية؛ لا نعرف إن كانت تعكس سياسة أمانة حقيقية."]
    if o.get("dev_unseen_templates"):
        L += ["", "### قوالب dev غير الموجودة في التدريب", ""] + [f"- {c}" for c in o["dev_unseen_templates"]]
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    res = run()
    print(json.dumps({k: res[k] for k in ["sizes", "overlap"]}, ensure_ascii=False, indent=1))
