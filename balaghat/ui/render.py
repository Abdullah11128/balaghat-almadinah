"""بناء HTML لكل أجزاء الواجهة. دوال نقية: تأخذ بيانات وتعيد نصًا، وكل نص خارجي يُهرَّب."""
from __future__ import annotations

import base64
import html
import math
import os
from collections.abc import Iterable

from ..ai.errors import SETUP_STEPS_AR, GeminiError, InvalidApiKey, MissingApiKey
from ..ai.schemas import ChatTurnResult, ComplaintAnalysis, LinkAssessment, RepairComparison
from ..config import DEPARTMENTS
from ..engine import PRIORITY_AR, URGENCY_AR, Decision
from ..quality import LABELS_AR, QualityScore
from ..similarity import Link
from ..store import SOURCE_AR, STATUS_AR, Complaint, StorageError, User

URGENCY_TONE = {"urgent": "stop", "uncertain": "warn", "non_urgent": "go"}
CONSISTENCY_AR = {"no_image": "لا توجد صورة", "consistent": "متطابقان", "partially_consistent": "تطابق جزئي",
                  "inconsistent": "غير متطابقين", "cannot_determine": "لا يمكن الحكم"}
IMAGE_STATUS_AR = {"clear": "واضحة", "unclear": "غير واضحة", "irrelevant": "لا تخص بلاغًا بلديًا"}
REPAIR_AR = {"appears_resolved": ("تبدو المشكلة محلولة", "go"), "partially_resolved": ("محلولة جزئيًا", "warn"),
             "not_resolved": ("ما زالت ظاهرة", "stop"), "cannot_determine": ("لا يمكن الحكم من الصورتين", "warn")}
PLACE_AR = {"likely": "المكان نفسه على الأرجح", "unlikely": "المكان مختلف على الأرجح", "cannot_determine": "لا يمكن تأكيد المكان"}
RELATION_AR = {"possible": ("ارتباط محتمل", "warn"), "unlikely": ("ارتباط مستبعد", ""),
               "insufficient_information": ("المعلومات لا تكفي", "")}
LINK_AR = {"duplicate": "مكرر", "correlation": "مترابط"}
ROLE_AR = {"citizen": "مواطن", "employee": "موظف", "admin": "مدير"}
# ما يراه المواطن: كلمات بسيطة، بلا أسماء أقسام ولا نتائج تحليل
CITIZEN_STATUS_AR = {"pending_analysis": "قيد المراجعة", "in_review": "قيد المراجعة", "auto_routed": "أُحيل إلى القسم المختص",
                     "in_progress": "قيد المعالجة", "closed": "انتهى"}
CITIZEN_STEP = {"pending_analysis": 1, "in_review": 1, "auto_routed": 1, "in_progress": 2, "closed": 3}
_PYTHON = ".\\.venv\\Scripts\\python.exe" if os.name == "nt" else ".venv/bin/python"
EVENT_AR = {"submitted": "استلام البلاغ", "reply": "رد على المواطن", "conversation": "كلام المواطن كما كتبه", "reanalyzed": "إعادة التحليل", "employee_update": "تحديث موظف",
            "repair_compared": "مقارنة صورة المتابعة", "link_confirmed": "تأكيد ارتباط", "link_dismissed": "استبعاد ارتباط"}


def esc(value: object) -> str:
    return html.escape(str(value if value is not None else ""), quote=True)


def said(value: object) -> str:
    """كلام Gemini أو المواطن: قد يخالف لغة الواجهة، فيُعزل اتجاهه عن الجملة حوله."""
    return f"<bdi>{esc(value)}</bdi>"


def wrap(*parts: str) -> str:
    return f'<div class="blg" dir="rtl">{"".join(parts)}</div>'


def chip(text: str, tone: str = "") -> str:
    return f'<span class="chip {tone}">{esc(text)}</span>'


def chips(items: Iterable[str], tone: str = "") -> str:
    return '<div class="chips">' + "".join(chip(i, tone) for i in items) + "</div>"


def sheet(title: str, body: str) -> str:
    head = f'<div class="h" role="heading" aria-level="3">{esc(title)}</div>' if title else ""
    return f'<section class="sheet">{head}{body}</section>'


def figures(items: list[tuple[str, object]]) -> str:
    return '<div class="figures">' + "".join(
        f'<div><div class="muted small">{esc(k)}</div><div class="num">{esc(v)}</div></div>' for k, v in items) + "</div>"


def notice(title: str, body: str = "", tone: str = "info") -> str:
    """‏`body` نص عادي يُهرَّب هنا."""
    text = f"<div>{esc(body)}</div>" if body else ""
    return f'<div class="notice {tone}" role="status"><div class="t">{esc(title)}</div>{text}</div>'


def loading(text: str) -> str:
    return wrap(f'<div class="notice" role="status"><div class="wait"><i></i><span>{esc(text)}</span></div></div>')


def error(exc: Exception) -> str:
    if isinstance(exc, (GeminiError, StorageError)):
        out = notice(exc.title_ar, exc.hint_ar, "stop")
        return wrap(out, setup_steps()) if isinstance(exc, (MissingApiKey, InvalidApiKey)) else wrap(out)
    if isinstance(exc, (ValueError, KeyError)):
        return wrap(notice(str(exc.args[0]) if exc.args else "تحقق من المدخلات.", "", "warn"))
    return wrap(notice("حدث خطأ غير متوقع", "التفاصيل في نافذة التشغيل.", "stop"))


def setup_steps() -> str:
    return sheet("إعداد مفتاح Gemini", '<ul class="plain">' + "".join(
        f"<li>{esc(line)}</li>" for line in SETUP_STEPS_AR.splitlines()) + "</ul>")


def plate(title: str, under: str, *, staff: bool = False) -> str:
    return f'<div class="plate{" staff" if staff else ""}"><div class="ar">{esc(title)}</div><div class="en">{esc(under)}</div></div>'


def masthead(name: str, role: str) -> str:
    staff = role != "citizen"
    sign = plate("بلاغات المدينة", "بوابة الموظف" if staff else "بوابة المواطن", staff=staff)
    about = (f'<div class="chips">{chip(ROLE_AR[role], "sign")}</div>' if staff else
             '<div class="muted">أرسل بلاغك وتابع حالته أولًا بأول.</div><div class="small muted">موقع تجريبي. للحالات الطارئة اتصل بـ 911.</div>')
    return wrap(f'<div class="masthead">{sign}<div class="about"><div class="hi"><span>أهلًا،</span> <bdi>{esc(name)}</bdi></div>{about}</div></div>')


def sign_out_link(portal: str) -> str:
    return wrap(f'<div style="text-align:center"><a href="/{portal}/logout">تسجيل الخروج</a></div>')


# --------------------------------------------------------------------------- التنبيهات
def notification_title(n: dict) -> str:
    cid = n["complaint_id"]
    return {"status": f"بلاغك {cid}: {CITIZEN_STATUS_AR.get(n['detail'], '')}", "reply": f"وصلك رد على بلاغك {cid}",
            "urgent": f"بلاغ عاجل جديد {cid}", "review": f"بلاغ جديد ينتظر المراجعة {cid}"}[n["kind"]]


def notifications(items: list[dict]) -> str:
    if not items:
        return wrap(notice("لا توجد تنبيهات", "", ""))
    rows = "".join(f'<div class="bell{"" if n["seen"] else " new"}"><div class="t">{esc(notification_title(n))}</div>'
                   + (f'<div class="reply">{esc(n["detail"])}</div>' if n["kind"] == "reply" else "")
                   + f'<div class="small muted ltr">{n["at"]:%Y-%m-%d %H:%M}</div></div>' for n in items)
    return wrap(sheet("التنبيهات", rows))


def desktop_data(n: dict, user: str, desktop: bool) -> str:
    """بيانات يقرؤها المتصفح ليعرض تنبيه الجهاز. لا تظهر في الصفحة."""
    return (f'<div hidden data-blg-new="{n["id"]}" data-user="{esc(user)}" data-desktop="{1 if desktop else ""}" '
            f'data-title="{esc(notification_title(n))}" data-body="{esc(n["detail"][:140] if n["kind"] == "reply" else "")}"></div>')


# --------------------------------------------------------------------------- التحليل
def _highlight(text: str, quotes: list[str]) -> str:
    out = esc(text)
    for q in sorted({q for q in quotes if q}, key=len, reverse=True):
        e = esc(q)
        if e in out and f"<mark>{e}" not in out:
            out = out.replace(e, f"<mark>{e}</mark>", 1)
    return out


def meter(label: str, value: float, threshold: float | None = None) -> str:
    v = min(max(value, 0.0), 1.0)
    tick = f'<span class="tick" style="inset-inline-start:calc({threshold:.4f} * 100%)" title="العتبة {threshold:.2f}"></span>' if threshold is not None else ""
    return (f'<div class="meter"><div class="top"><span>{esc(label)}</span><b class="ltr">{v:.2f}</b></div>'
            f'<div class="track"><span class="fill" style="width:{v * 100:.1f}%"></span>{tick}</div></div>')


def verdict(department: str, d: Decision, urgency: str | None = None) -> str:
    u = urgency or d.urgency
    route, tone = ("معالجة آلية", "go") if d.is_auto else ("مراجعة موظف", "warn")
    dept = plate(department or "لم يُحدد القسم", "القسم")
    return (f'<div class="verdict">{dept}'
            f'<div class="cell {URGENCY_TONE[u]}"><div class="muted small">الاستعجال</div><div class="v">{esc(URGENCY_AR[u])}</div>'
            f'<div class="small muted">الأولوية {esc(PRIORITY_AR[d.priority])}</div></div>'
            f'<div class="cell {tone}"><div class="muted small">قرار المحرك</div><div class="v">{route}</div>'
            f'<div class="small muted">{"اجتاز كل البوابات" if d.is_auto else f"أوقفته {len(d.reasons)} من {len(d.gates)} بوابات"}</div></div></div>')


def decision_path(d: Decision) -> str:
    rows = []
    for g in d.gates:
        mark = '<span class="mark ok" aria-label="اجتاز">✓</span>' if g.passed else '<span class="mark no" aria-label="توقف"><span>قف</span></span>'
        rows.append(f'<div class="gate {"ok" if g.passed else "no"}">{mark}<div class="n">{esc(g.label)}</div><div class="d">{said(g.detail)}</div></div>')
    return f'<div class="road">{"".join(rows)}</div>'


def image_panel(a: ComplaintAnalysis) -> str:
    if a.image.status == "no_image":
        return sheet("الصورة", '<div class="muted">لم تُرفق صورة، والحكم مبني على النص وحده.</div>')
    tone = {"consistent": "go", "inconsistent": "stop", "partially_consistent": "warn"}.get(a.text_image_consistency, "")
    rows = [f'<div class="chips">{chip("الصورة " + IMAGE_STATUS_AR[a.image.status])}{chip("النص والصورة: " + CONSISTENCY_AR[a.text_image_consistency], tone)}</div>',
            f"<div>{said(a.image.visible_description)}</div>"]
    if a.image.visible_issue:
        rows.append(f"<div><b>المشكلة الظاهرة:</b> {said(a.image.visible_issue)}</div>")
    if a.image.suggested_department != "none":
        rows.append(f"<div><b>القسم المقترح من الصورة وحدها:</b> {esc(a.image.suggested_department)}</div>")
    if a.consistency_note:
        rows.append(f"<div><b>المقارنة مع النص:</b> {said(a.consistency_note)}</div>")
    if a.image.urgency_evidence:
        rows.append(f"<div><b>ما يدل على الخطر:</b> {said('، '.join(a.image.urgency_evidence))}</div>")
    if a.image.limitations:
        rows.append(f'<div class="muted"><b>ما لا تثبته الصورة:</b> {said(a.image.limitations)}</div>')
    rows.append('<div class="muted small">قراءة الصورة من قدرات Gemini متعددة الوسائط، وليست من نموذج رؤية مدرّب لهذا المشروع.</div>')
    return sheet("الصورة", "".join(rows))


def quality_panel(q: QualityScore) -> str:
    parts = [f'<div><b style="font-size:1.4rem">{q.score}</b> <span class="muted">من 100، {esc(q.level_ar)}</span></div>']
    parts.append('<div class="chips">' + "".join(chip("✓ " + LABELS_AR[k], "go") for k in q.present)
                 + "".join(chip("ناقص: " + LABELS_AR[k], "warn") for k in q.missing) + "</div>")
    if q.advice_ar:
        parts.append('<ul class="plain muted small">' + "".join(f"<li>{esc(x)}</li>" for x in q.advice_ar) + "</ul>")
    return sheet("اكتمال البلاغ", "".join(parts))


def analysis_view(a: ComplaintAnalysis, d: Decision, q: QualityScore, *, text: str, examples: list[dict] | None = None,
                  model: str = "", footnote: str = "") -> str:
    quotes = "" if not a.text_evidence else (
        '<div class="small muted">الكلمات المظللة هي ما استند إليه Gemini من نص البلاغ.</div>')
    why = [f'<blockquote class="said">{_highlight(text, a.text_evidence) if text else "بلاغ بصورة دون نص"}</blockquote>{quotes}',
           f"<div><b>المشكلة:</b> {said(a.detected_problem)}</div>", f"<div><b>الملخص:</b> {said(a.summary)}</div>",
           f"<div><b>لماذا هذا القسم:</b> {said(a.department_reason)}</div>",
           f"<div><b>لماذا هذا الاستعجال:</b> {said(a.urgency_reason)}</div>"]
    if a.alternative_department != "none":
        why.append(f"<div><b>قسم محتمل آخر:</b> {esc(a.alternative_department)}</div>")
    if a.hazards:
        why.append(f'<div style="margin-top:6px"><b>المخاطر المذكورة أو الظاهرة</b>{chips(a.hazards, "stop")}</div>')
    why.append(f'<div style="margin-top:6px"><b>الإجراء المقترح:</b> {said(a.recommended_action)}</div>')
    conf = (meter("القسم", a.department_confidence) + meter("الاستعجال", a.urgency_confidence)
            + meter("الإشارة المستخدمة في القرار (الأقل)", d.confidence_signal, d.threshold)
            + f'<div class="muted small">العلامة الداكنة هي العتبة {d.threshold:.2f}. الثقة تقدير ذاتي يذكره Gemini، '
              'فلا تعني 0.90 أن القرار صحيح بنسبة 90%.</div>')
    ex = ""
    if examples:
        rows = "".join(f'<tr><td class="txt">{esc(e["text"])}</td><td>{esc(e["department"])}</td>'
                       f'<td>{"عاجل" if e["urgent"] else "غير عاجل"}</td></tr>' for e in examples)
        ex = (f'<details><summary>بلاغات تدريب مشابهة أُرسلت مع الطلب ({len(examples)})</summary><div class="scroll">'
              f'<table class="data"><thead><tr><th>النص</th><th>القسم</th><th>الاستعجال</th></tr></thead><tbody>{rows}</tbody></table></div></details>')
    foot = f'<div class="muted small">النموذج <span class="ltr">{esc(model)}</span>. {esc(footnote)}</div>' if model else ""
    return wrap(verdict(a.department, d), '<div class="two" style="margin-bottom:12px">',
                sheet("كيف فهم Gemini البلاغ", "".join(why)), sheet("مسار القرار", decision_path(d)), "</div>",
                '<div class="two" style="margin-bottom:12px">', image_panel(a), sheet("إشارة الثقة", conf), quality_panel(q), "</div>",
                sheet("الشرح للمواطن", f"<div>{said(a.citizen_explanation)}</div>{ex}{foot}"))


def analysis_empty() -> str:
    return wrap(notice("لا يوجد تحليل بعد", "اكتب بلاغًا أو ارفع صورة ثم اضغط «حلّل البلاغ». لا يُحفظ شيء من هذه الصفحة."))


# --------------------------------------------------------------------------- بوابة المواطن
def citizen_error(exc: Exception) -> str:
    """لا تظهر للمواطن أسماء خدمات ولا تفاصيل تقنية، بل ما يفعله الآن."""
    if isinstance(exc, ValueError):                    # رسائل المدخلات والحساب مكتوبة له أصلًا
        return wrap(notice(str(exc.args[0]) if exc.args else "تحقق من المدخلات.", "", "warn"))
    return wrap(notice("تعذّر إرسال البلاغ الآن", "ما كتبته باقٍ كما هو. حاول مرة أخرى بعد قليل.", "stop"))


def progress_panel(r: ChatTurnResult | None, *, has_image: bool = False, has_place: bool = False) -> str:
    """ما وصلنا من المواطن وما بقي، دون إظهار كيف فُهم البلاغ."""
    described = bool(r and r.complaint_text and "problem_description" not in r.missing_information)
    items = [("وصف المشكلة", described), ("المكان", has_place or bool(r and (r.district or r.location_text))), ("صورة (اختيارية)", has_image)]
    body = '<ul class="checks">' + "".join(f'<li class="{"ok" if ok else ""}"><b aria-label="{"وصل" if ok else "لم يصل بعد"}">{"✓" if ok else "○"}</b><span>{esc(label)}</span></li>'
                                           for label, ok in items) + "</ul>"
    out = sheet("بلاغك", body + (f'<div class="chips" style="margin-top:8px">{chip("جاهز للإرسال", "go")}</div>' if r and r.stage == "ready" else ""))
    if r and r.immediate_danger:
        out = notice("قد يكون هناك خطر الآن", "ابتعد عن المكان واتصل بالطوارئ 911 قبل إكمال البلاغ.", "stop") + out
    return wrap(out)


def receipt(c: Complaint) -> str:
    return wrap(notice(f"استلمنا بلاغك برقم {c.id}", "تابع حالته والردود عليه من «بلاغاتي».", "go"))


def _lane(status: str) -> str:
    now = CITIZEN_STEP[status]
    names = ["استلمناه", CITIZEN_STATUS_AR["auto_routed" if status == "auto_routed" else "in_review"], "قيد المعالجة", "انتهى"]
    return '<ol class="lane">' + "".join(
        f'<li class="{"done" if i < now or now == 3 else "now" if i == now else ""}"{" aria-current=step" if i == now else ""}>{esc(n)}</li>' for i, n in enumerate(names)) + "</ol>"


def citizen_cases(rows: list[tuple[Complaint, list[dict]]]) -> str:
    if not rows:
        return wrap(notice("ما أرسلت أي بلاغ بعد", "أرسل أول بلاغ من «بلاغ جديد»، وتظهر حالته هنا.", "info"))
    when = lambda d: f'<span class="small muted ltr">{d:%Y-%m-%d %H:%M}</span>'  # noqa: E731

    def case(c: Complaint, steps: list[dict], first: bool) -> str:
        place = "، ".join(f"<span>{esc(x)}</span>" for x in dict.fromkeys((c.district, c.location)) if x)
        log = []
        for e in steps:
            if e["action"] == "reply":
                log.append(f'<div><b>رد البلدية</b> {when(e["at"])}<div class="reply">{esc(e["detail"])}</div></div>')
            else:
                label = "استلمنا البلاغ" if e["action"] == "submitted" else CITIZEN_STATUS_AR.get(e["detail"], "")
                log.append(f'<div><span>{esc(label)}</span> {when(e["at"])}</div>')
        info = (f'<div><b>المكان:</b> {place}</div>' if place else "") + ('<div class="muted">أرفقت صورة مع البلاغ.</div>' if c.image_path else "")
        replies = sum(e["action"] == "reply" for e in steps)
        return (f'<details class="case"{" open" if first else ""}><summary><div class="line1"><b class="ltr">{esc(c.id)}</b><span class="chips">'
                f'{chip("فيه رد من البلدية", "sign") if replies else ""}{chip(CITIZEN_STATUS_AR[c.status], "go" if c.status == "closed" else "warn")}</span></div>'
                f'<div class="said1">{esc(c.text[:220]) or "بلاغ بصورة"}{"…" if len(c.text) > 220 else ""}</div>{_lane(c.status)}</summary>'
                f'<div class="more">{info}<div class="h" style="margin-top:10px">ما حدث حتى الآن</div>{"".join(log)}</div></details>')
    return wrap("".join(case(c, steps, i == 0) for i, (c, steps) in enumerate(rows)))


# --------------------------------------------------------------------------- لوحة الموظف
def department_bars(counts: dict[str, int]) -> str:
    top = max(counts.values(), default=0)
    if not top:
        return '<div class="muted">لا توجد بلاغات مصنّفة بعد.</div>'
    total = sum(counts.values())
    rows = "".join(
        f'<div>{esc(d)}</div><div class="b" title="{esc(d)}: {counts.get(d, 0)} من {total}">'
        f'<i style="width:{counts.get(d, 0) / top * 86:.1f}%;{"visibility:hidden;min-width:0" if not counts.get(d) else ""}"></i><b>{counts.get(d, 0)}</b></div>'
        for d in sorted(DEPARTMENTS, key=lambda x: -counts.get(x, 0)))
    return f'<div class="bars">{rows}</div>'


def dashboard(stats: dict, duplicate_groups: int) -> str:
    if not stats["total"]:
        return wrap(notice("لا توجد بلاغات محفوظة بعد", "تظهر هنا بلاغات المواطنين فور إرسالها. وللتجربة استورد عينة من تبويب «عينة للعرض»."))
    figs = figures([("كل البلاغات", stats["total"]), ("عاجل", stats["urgent"]), ("غير محسوم", stats["uncertain"]),
                    ("عولج آليًا", stats["auto"]), ("حُوّل لموظف", stats["review"]), ("مجموعات مكررة محتملة", duplicate_groups)])
    warn = notice(f"{stats['pending_analysis']} بلاغ بانتظار التحليل", "افتح البلاغ في «مراجعة بلاغ» واضغط «أعد التحليل».", "warn") if stats["pending_analysis"] else ""
    return wrap(warn, figs, sheet("توزيع البلاغات على الأقسام", department_bars(stats["by_department"])))


def complaints_table(rows: list[Complaint], total: int, limit: int = 25) -> str:
    if not total:
        return ""
    if not rows:
        return wrap(notice("لا توجد نتائج", "غيّر كلمة البحث أو الفلاتر.", "warn"))
    body = "".join(
        f'<tr><td><b class="ltr">{esc(c.id)}</b><br><span class="small muted ltr">{c.created_at:%Y-%m-%d %H:%M}</span></td>'
        f'<td class="txt">{esc(c.text[:170]) or "صورة دون نص"}{"…" if len(c.text) > 170 else ""}'
        f'{"<div>" + chip(SOURCE_AR["dataset"]) + "</div>" if c.source == "dataset" else ""}</td>'
        f'<td>{esc(c.district) or "—"}</td><td>{esc(c.final_department) or "—"}</td>'
        f'<td>{chip(URGENCY_AR[c.final_urgency], URGENCY_TONE[c.final_urgency])}</td><td>{esc(STATUS_AR[c.status])}</td></tr>'
        for c in rows[:limit])
    more = f" (يظهر أول {limit})" if len(rows) > limit else ""
    return wrap(f'<section class="sheet"><div class="muted small">{len(rows)} من {total} بلاغ{more}</div><div class="scroll"><table class="data"><thead><tr>'
                f"<th>الرقم</th><th>النص</th><th>الحي</th><th>القسم</th><th>الاستعجال</th><th>الحالة</th></tr></thead><tbody>{body}</tbody></table></div></section>")


def photo(image: bytes | None, caption: str) -> str:
    if image is None:
        return ""
    data = base64.b64encode(image).decode("ascii")
    return f'<figure><img alt="{esc(caption)}" src="data:image/jpeg;base64,{data}"><figcaption class="small muted">{esc(caption)}</figcaption></figure>'


def _event_detail(e: dict) -> str:
    text = e["detail"]
    if e["action"].startswith("link_"):
        kind, _, other = text.partition(": ")
        text = f"{LINK_AR.get(kind, kind)}: {other}"
    elif e["action"] == "employee_update":          # كل تغيير عبارة مستقلة، فتُترجم وحدها
        parts = text.split("، ")
        parts = [" ".join(URGENCY_AR.get(w, w) for w in x.split(" ")) if x.startswith("الاستعجال: ") else x for x in parts]
        return "، ".join(f"<span>{esc(x)}</span>" for x in parts)
    return esc(REPAIR_AR[text][0] if text in REPAIR_AR else text)


def complaint_detail(c: Complaint, events: list[dict], image: bytes | None, followups: list[tuple[dict, bytes | None]],
                     owner: User | None = None) -> str:
    d = Decision.from_dict(c.decision)
    info = (f'<blockquote class="said">{esc(c.text) or "بلاغ بصورة دون نص"}</blockquote><div class="chips">{chip(STATUS_AR[c.status], "sign")}'
            f'{chip("المصدر: " + SOURCE_AR.get(c.source, c.source))}{chip("الحي: " + (c.district or "غير محدد"))}'
            f'{chip("الموقع: " + c.location) if c.location and c.location != c.district else ""}</div>')
    if owner:
        info += f'<div style="margin-top:8px"><b>مقدم البلاغ:</b> <bdi>{esc(owner.name)}</bdi> <span class="ltr muted">{esc(owner.email)}</span></div>'
    if image:
        info += f'<div class="photos" style="margin-top:10px">{photo(image, "صورة البلاغ")}</div>'
    elif c.image_path:
        info += notice("تعذّر تحميل صورة البلاغ", "اختر البلاغ مرة أخرى بعد قليل.", "warn")
    overridden = []
    if c.employee_department and c.employee_department != c.department:
        overridden.append(f"القسم من «{c.department or 'غير مصنّف'}» إلى «{c.employee_department}»")
    if c.employee_urgency and c.employee_urgency != c.urgency:
        overridden.append(f"الاستعجال من «{URGENCY_AR[c.urgency]}» إلى «{URGENCY_AR[c.employee_urgency]}»")
    note = notice("عدّل موظف نتيجة النظام", "، ".join(overridden)) if overridden else ""
    parts = [verdict(c.final_department, d, c.final_urgency), note, '<div class="two" style="margin-bottom:12px">', sheet(f"البلاغ {c.id}", info),
             sheet("مسار القرار", decision_path(d)), "</div>"]
    if c.analysis:
        a = ComplaintAnalysis.model_validate(c.analysis)
        why = (f"<div><b>المشكلة:</b> {said(a.detected_problem)}</div><div><b>لماذا هذا القسم:</b> {said(a.department_reason)}</div>"
               f"<div><b>لماذا هذا الاستعجال:</b> {said(a.urgency_reason)}</div><div><b>الإجراء المقترح:</b> {said(a.recommended_action)}</div>")
        parts += ['<div class="two" style="margin-bottom:12px">', sheet("تفسير Gemini", why)]
        if a.image.status != "no_image":
            parts.append(image_panel(a))
        if c.quality:
            parts.append(quality_panel(QualityScore(**c.quality)))
        parts.append("</div>")
    else:
        parts.append(notice("لا يوجد تحليل لهذا البلاغ", c.error or "", "warn"))
    for f, after in followups:
        parts.append(repair_view(RepairComparison.model_validate(f["comparison"]), image, after, f["at"]))
    log = "".join(f'<tr><td><span class="ltr">{esc(e["at"].replace("T", " "))}</span></td><td>{esc(EVENT_AR.get(e["action"], e["action"]))}</td>'
                  f'<td>{_event_detail(e)}</td><td><bdi>{esc(e["actor"])}</bdi></td></tr>'
                  for e in events if e["action"] != "status")      # تغيّر الحالة مذكور في تحديث الموظف
    parts.append(sheet("سجل الإجراءات", f'<div class="scroll"><table class="data"><tbody>{log}</tbody></table></div>'))
    return wrap(*parts)


def repair_view(r: RepairComparison, before: bytes | None, after: bytes | None, at: str = "") -> str:
    label, tone = REPAIR_AR[r.status]
    body = (f'<div class="chips">{chip(label, tone)}{chip(PLACE_AR[r.same_place], "go" if r.same_place == "likely" else "warn")}</div>'
            f'<div class="photos" style="margin:10px 0">{photo(before, "قبل: " + r.before_description)}{photo(after, "بعد: " + r.after_description)}</div>'
            f"<div>{said(r.explanation)}</div>")
    if r.visible_changes:
        body += f"<div><b>ما تغيّر:</b> {said('، '.join(r.visible_changes))}</div>"
    if r.remaining_issues:
        body += f"<div><b>ما بقي:</b> {said('، '.join(r.remaining_issues))}</div>"
    body += (f'<div class="muted"><b>حدود المقارنة:</b> {said(r.limitations)}</div>'
             '<div class="small muted">الصور وحدها لا تؤكد الإصلاح. إغلاق البلاغ قرار الموظف.</div>')
    return sheet("مقارنة قبل وبعد" + (f" \u200e({at.replace('T', ' ')})\u200e" if at else ""), body)


def links_view(links: list[Link], complaints: dict[str, Complaint], groups: list[list[str]], reviews: dict) -> str:
    def side(cid: str) -> str:
        c = complaints[cid]
        return f'<div><b class="ltr">{esc(cid)}</b> <span class="muted small">{esc(c.final_department) or "غير مصنّف"}</span><br>{esc(c.text[:140]) or "صورة دون نص"}</div>'

    def row(x: Link) -> str:
        ok = reviews.get((*sorted((x.a, x.b)), x.kind)) == "confirmed"
        return (f'<div class="linkrow"><div class="two">{side(x.a)}{side(x.b)}</div><div class="chips" style="margin-top:6px">'
                f'{chip("أكده موظف", "go") if ok else chip("ينتظر التحقق", "warn")}{"".join(chip(r) for r in x.reasons)}</div></div>')

    dup, cor = [x for x in links if x.kind == "duplicate"], [x for x in links if x.kind == "correlation"]
    if not links:
        return wrap(notice("لا توجد بلاغات متشابهة الآن", "تظهر هنا المقترحات بعد حفظ أكثر من بلاغ في الحي نفسه خلال مدة قريبة."))
    size = "، ".join(str(len(g)) for g in groups[:8])
    head = f'<div class="muted small">عدد المجموعات {len(groups)}، وعدد البلاغات في كل منها: {size}. الأصول محفوظة كلها ولا يُحذف شيء.</div>' if groups else ""
    return wrap(
        sheet(f"مكرر محتمل ({len(dup)})", head + ("".join(map(row, dup[:25])) or '<div class="muted">لا يوجد.</div>')),
        sheet(f"قد تعود لحادث واحد ({len(cor)})", '<div class="muted small">ارتباط محتمل من تقارب المكان والزمن ونوع المشكلة، وليس سببًا مؤكدًا.</div>'
              + ("".join(map(row, cor[:25])) or '<div class="muted">لا يوجد.</div>')))


def link_assessment(r: LinkAssessment) -> str:
    label, tone = RELATION_AR[r.relation]
    return wrap(sheet("تقدير Gemini للارتباط", f'{chips([label], tone)}<div style="margin-top:6px">{said(r.explanation)}</div>'
                      f"<div><b>ما يُفحص ميدانيًا:</b> {said(r.what_to_check)}</div>"
                      '<div class="small muted">تقدير من النص فقط، ولا يثبت سببًا مشتركًا.</div>'))


# --------------------------------------------------------------------------- التقييم
def confusion(matrix: list[list[int]], labels: list[str], caption: str) -> str:
    top = max((max(r) for r in matrix), default=1) or 1
    head = "".join(f'<th scope="col">{esc(x)}</th>' for x in labels)
    rows = []
    for i, r in enumerate(matrix):
        cells = []
        for j, v in enumerate(r):
            share = v / top
            bg = "var(--well)" if v == 0 else f"color-mix(in srgb, var(--sign) {18 + 82 * share:.0f}%, var(--paper))"
            fg = "var(--ink-2)" if v == 0 else "#ffffff" if share > 0.42 else "var(--ink)"
            ring = "box-shadow: inset 0 0 0 2px var(--stop);" if v and i != j else ""
            cells.append(f'<td style="background:{bg};color:{fg};{ring}" title="الحقيقي {esc(labels[i])}، المتوقع {esc(labels[j])}: {v}">{v}</td>')
        rows.append(f'<tr><th scope="row">{esc(labels[i])}</th>{"".join(cells)}</tr>')
    return (f'<div class="small muted">{esc(caption)}</div><div class="scroll"><table class="matrix"><thead><tr><th>الحقيقي \\ المتوقع</th>{head}</tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></div>')


def _nice_step(top: float) -> float:
    """خطوة محور مدوّرة (1 أو 2 أو 5 × 10ⁿ) تعطي نحو أربعة خطوط."""
    raw = max(top, 0.01) / 4
    mag = 10 ** math.floor(math.log10(raw))
    return next(m * mag for m in (1, 2, 5, 10) if m * mag >= raw - 1e-12)


def line_chart(points: list[tuple[float, float]], chosen: float, *, title: str, unit: str = "", percent: bool = False) -> str:
    """خط واحد على محور واحد. المحور الأفقي هو العتبة."""
    W, H, L, R, T, B = 520, 220, 46, 16, 14, 34
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    x0, x1 = min(xs), max(xs)
    step = 0.25 if percent else _nice_step(max(ys))
    y1 = 1.0 if percent else step * max(1, math.ceil(max(ys) / step - 1e-9))
    X = lambda x: L + (x - x0) / ((x1 - x0) or 1) * (W - L - R)  # noqa: E731
    Y = lambda y: H - B - y / y1 * (H - T - B)  # noqa: E731
    fmt = (lambda v: f"{v:.0%}") if percent else (lambda v: f"{round(v, 2):g}")
    levels = [step * k for k in range(round(y1 / step) + 1)]
    grid = "".join(f'<line x1="{L}" x2="{W - R}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" stroke="var(--line)"/>'
                   f'<text x="{L - 8}" y="{Y(v) + 4:.1f}" text-anchor="end">{fmt(v)}</text>' for v in levels)
    ticks = "".join(f'<text x="{X(t):.1f}" y="{H - 12}" text-anchor="middle">{t:.1f}</text>' for t in (0.5, 0.6, 0.7, 0.8, 0.9, 1.0) if x0 <= t <= x1)
    path = " ".join(f'{"M" if i == 0 else "L"}{X(x):.1f},{Y(y):.1f}' for i, (x, y) in enumerate(points))
    near = min(points, key=lambda p: abs(p[0] - chosen))
    dots = "".join(f'<circle cx="{X(x):.1f}" cy="{Y(y):.1f}" r="9" fill="transparent"><title>العتبة {x:.2f}: {fmt(y)} {esc(unit)}</title></circle>' for x, y in points)
    anchor = "end" if X(near[0]) > W - 90 else "start"
    dx = -10 if anchor == "end" else 10
    ly = Y(near[1]) - 12 if Y(near[1]) > 34 else Y(near[1]) + 22
    mark = (f'<line x1="{X(near[0]):.1f}" x2="{X(near[0]):.1f}" y1="{T}" y2="{H - B}" stroke="var(--ink)"/>'
            f'<circle cx="{X(near[0]):.1f}" cy="{Y(near[1]):.1f}" r="5" fill="var(--sign-ink)" stroke="var(--paper)" stroke-width="2"/>'
            f'<text x="{X(near[0]) + dx:.1f}" y="{ly:.1f}" text-anchor="{anchor}" style="font-weight:700;fill:var(--ink)">{fmt(near[1])}</text>')
    return (f'<div><b>{esc(title)}</b><svg viewBox="0 0 {W} {H}" width="100%" role="img" aria-label="{esc(title)}" style="direction:ltr">'
            f'{grid}{ticks}<path d="{path}" fill="none" stroke="var(--sign-ink)" stroke-width="2" stroke-linejoin="round"/>{mark}{dots}</svg>'
            f'<div class="small muted" style="text-align:center">عتبة إشارة الثقة</div></div>')


def _pct(v: float) -> str:
    return f"{v * 100:.1f}%"


def evaluation_split(r: dict, title: str, lead: str) -> str:
    d, u, t = r["department"], r["urgency"]["urgent_or_uncertain"], r["at_threshold"]
    figs = figures([("دقة القسم", _pct(d["accuracy"])), ("macro-F1 للقسم", f"{d['macro_f1']:.3f}"), ("Recall للعاجل", _pct(u["recall"])),
                    ("نسبة المعالجة الآلية", _pct(t["automation_coverage"])), ("نسبة مراجعة الموظف", _pct(t["human_review_rate"])),
                    ("عاجل عولج آليًا", t["missed_urgent_auto"])])
    per = "".join(f'<tr><td>{esc(c["department"])}</td><td class="num">{c["precision"]:.3f}</td><td class="num">{c["recall"]:.3f}</td>'
                  f'<td class="num">{c["f1"]:.3f}</td><td class="num">{c["support"]}</td></tr>' for c in d["per_class"])
    per = ('<div class="scroll"><table class="data"><thead><tr><th>القسم</th><th class="num">Precision</th><th class="num">Recall</th><th class="num">F1</th>'
           f'<th class="num">العدد</th></tr></thead><tbody>{per}</tbody></table></div>')
    urg = confusion([[u["tn"], u["fp"]], [u["fn"], u["tp"]]], ["غير عاجل", "عاجل"], "«غير محسوم» محسوب مع العاجل لأنه يذهب لموظف بأولوية مرتفعة.")
    urg += f'<div style="margin-top:8px">Precision <b>{u["precision"]:.3f}</b>، Recall <b>{u["recall"]:.3f}</b>، F1 <b>{u["f1"]:.3f}</b></div>'
    dec = (f'<table class="data"><tbody><tr><td>بلاغات عولجت آليًا</td><td class="num">{t["auto"]}</td></tr><tr><td>منها صحيح</td><td class="num">{t["correct_auto"]}</td></tr>'
           f'<tr><td>منها خاطئ (قسم خاطئ أو عاجل)</td><td class="num">{t["incorrect_auto"]}</td></tr><tr><td>أخطاء القسم في كل البلاغات</td><td class="num">{t["department_errors"]}</td></tr>'
           f'<tr><td>التكلفة التقديرية</td><td class="num">{t["cost"]}</td></tr></tbody></table>')
    bins = "".join(f'<tr><td><span class="ltr">{esc(b["range"])}</span></td><td class="num">{b["n"]}</td><td class="num">{_pct(b["observed_accuracy"])}</td></tr>' for b in r["confidence_bins"])
    bins = (f'<table class="data"><thead><tr><th>ثقة Gemini في القسم</th><th class="num">العدد</th><th class="num">الدقة الفعلية</th></tr></thead><tbody>{bins}</tbody></table>'
            '<div class="small muted">يبيّن الجدول الفرق بين ما يقوله Gemini عن ثقته وما حدث فعلًا.</div>')
    meta = (f'<div class="muted small">{esc(lead)} العدد {r["n"]}. النموذج <span class="ltr">{esc(r["model"])}</span>، العتبة {r["chosen_threshold"]:.2f}، '
            f'تاريخ التشغيل <span class="ltr">{esc(r["generated_at_utc"][:10])}</span>.</div>')
    return (sheet(title, meta) + figs + sheet("القسم: الحقيقي مقابل المتوقع", confusion(d["confusion"], DEPARTMENTS, "الإطار الأحمر يعني خطأ."))
            + '<div class="two wide" style="margin-bottom:12px">' + sheet("مقاييس كل قسم", per) + sheet("كشف العاجل", urg) + sheet("قرارات المحرك", dec)
            + sheet("هل الثقة موثوقة؟", bins) + "</div>")


def evaluation_missing() -> str:
    return wrap(notice("لم يُشغّل تقييم Gemini بعد", "لا تظهر هنا أي أرقام قبل تشغيله على بياناتك وبمفتاحك.", "warn"),
                sheet("تشغيل التقييم", "<div>نفّذ في نافذة الأوامر داخل مجلد المشروع:</div>"
                      f"<pre>{_PYTHON} -m balaghat.gemini_eval --estimate\n{_PYTHON} -m balaghat.gemini_eval</pre>"
                      "<div>الأمر الأول يعرض عدد الطلبات فقط. الثاني يختار العتبة من عينة تحقق مأخوذة من ملف التدريب، ثم يقيس على 124 بلاغًا لم تُستخدم في الاختيار. "
                      "إن انتهت الحصة فأعد الأمر لاحقًا وسيكمل من حيث توقف.</div>"))


def threshold_lab(table, threshold: float, chosen: float) -> str:
    """تجربة العتبة والتكاليف على تنبؤات التحقق المحفوظة، بلا طلبات جديدة."""
    rows = table.to_dict("records")
    now = min(rows, key=lambda r: abs(r["threshold"] - threshold))
    best = min(rows, key=lambda r: abs(r["threshold"] - chosen))
    figs = figures([("التكلفة عند عتبتك", now["cost"]), ("معالجة آلية", _pct(now["automation_coverage"])), ("خطأ آلي", now["incorrect_auto"]),
                    ("عاجل عولج آليًا", now["missed_urgent_auto"]), ("أفضل عتبة بهذه الأوزان", f"{chosen:.2f}"), ("تكلفة أفضل عتبة", best["cost"])])
    charts = ('<div class="two">' + line_chart([(r["threshold"], r["cost"]) for r in rows], now["threshold"], title="التكلفة التقديرية", unit="وحدة")
              + line_chart([(r["threshold"], r["automation_coverage"]) for r in rows], now["threshold"], title="نسبة المعالجة الآلية", percent=True) + "</div>")
    body = "".join(f'<tr class="{"hit" if r is now else ""}"><td class="num">{r["threshold"]:.2f}</td><td class="num">{r["auto"]}</td><td class="num">{r["review"]}</td>'
                   f'<td class="num">{r["correct_auto"]}</td><td class="num">{r["incorrect_auto"]}</td><td class="num">{r["missed_urgent_auto"]}</td>'
                   f'<td class="num">{r["wrong_department_auto"]}</td><td class="num">{r["cost"]}</td></tr>' for r in rows)
    tbl = ('<details><summary>كل العتبات</summary><div class="scroll"><table class="data"><thead><tr><th class="num">العتبة</th><th class="num">آلي</th><th class="num">موظف</th>'
           '<th class="num">آلي صحيح</th><th class="num">آلي خاطئ</th><th class="num">عاجل آلي</th><th class="num">قسم خاطئ</th><th class="num">التكلفة</th></tr></thead>'
           f"<tbody>{body}</tbody></table></div></details>")
    return wrap(figs, sheet("أثر العتبة على بيانات التحقق", charts + tbl
                            + '<div class="small muted">الأوزان افتراضات قابلة للتعديل، وليست تكاليف رسمية لأي بلدية. لا تُستخدم بيانات الاختبار هنا.</div>'))


def baseline_view(m: dict | None, gemini_test: dict | None) -> str:
    """مقارنة على ملف dev نفسه. الأرقام من reports/metrics.json (النموذج الأساسي) ومن نتائج Gemini إن وُجدت."""
    if not m:
        return ""
    base = m["final_dev_with_policy"]["all_reports"]
    rows = [("النموذج الأساسي (TF-IDF وانحدار لوجستي)", base["department_accuracy"], base["department_macro_f1"], base["urgent"]["recall"], base["urgent"]["precision"])]
    if gemini_test:
        u = gemini_test["urgency"]["urgent_or_uncertain"]
        rows.append((f"Gemini ({gemini_test['model']})", gemini_test["department"]["accuracy"], gemini_test["department"]["macro_f1"], u["recall"], u["precision"]))
    body = "".join(f'<tr><td>{esc(n)}</td>' + "".join(f'<td class="num">{v:.3f}</td>' for v in vals) + "</tr>" for n, *vals in rows)
    return wrap(sheet("مقارنة مع النموذج الأساسي على 124 بلاغًا (dev)",
                      '<div class="scroll"><table class="data"><thead><tr><th>الطريقة</th><th class="num">دقة القسم</th><th class="num">macro-F1</th><th class="num">Recall للعاجل</th>'
                      f'<th class="num">Precision للعاجل</th></tr></thead><tbody>{body}</tbody></table></div>'
                      '<div class="small muted">عتبة النموذج الأساسي اختيرت سابقًا على dev نفسه، فأرقامه متفائلة. عتبة Gemini تُختار من التدريب فقط.</div>'))


# --------------------------------------------------------------------------- الإعدادات
def settings_status(*, has_key: bool, model: str, usage: dict, limit: int, rpm: int, threshold: float, threshold_source: str,
                    saved_ar: str) -> str:
    rows = [("المفتاح", chip("موجود في ملف \u200e.env\u200e", "go") if has_key else chip("غير موجود", "stop")),
            ("النموذج", f'<span class="ltr">{esc(model)}</span>'),
            ("طلبات اليوم", f"{usage['requests']} من حد {limit}"), ("حد الدقيقة", str(rpm)),
            ("رموز اليوم", f"{usage['prompt_tokens']:,} مدخلة، {usage['output_tokens']:,} مخرجة"),
            ("ردود محفوظة", f"{usage['cached_responses']} (تُعاد دون طلب جديد)"),
            ("عتبة القرار", f"{threshold:.2f}، {esc(threshold_source)}"), ("حفظ البلاغات والصور", esc(saved_ar))]
    body = "".join(f"<tr><th>{k}</th><td>{v}</td></tr>" for k, v in rows)
    return wrap(sheet("حالة Gemini والحفظ", f'<table class="data"><tbody>{body}</tbody></table>'), "" if has_key else setup_steps())


# --------------------------------------------------------------------------- الحسابات
def accounts_table(users: list[User]) -> str:
    staff, citizens = [u for u in users if u.is_staff], [u for u in users if not u.is_staff]

    def rows(group: list[User]) -> str:
        return "".join(f'<tr class="{"" if u.active else "off"}"><td><bdi>{esc(u.name)}</bdi></td><td><span class="ltr">{esc(u.email)}</span></td><td>{esc(ROLE_AR[u.role])}</td>'
                       f'<td>{chip("مفعّل", "go") if u.active else chip("موقوف", "stop")}{" " + chip("لم يغيّر كلمته المؤقتة", "warn") if u.must_change_password else ""}</td>'
                       f'<td><span class="ltr small muted">{u.created_at:%Y-%m-%d}</span></td></tr>' for u in group)

    def table(group: list[User]) -> str:
        return ('<div class="scroll"><table class="data"><thead><tr><th>الاسم</th><th>البريد الإلكتروني</th><th>نوع الحساب</th><th>الحالة</th><th>أُنشئ</th></tr></thead>'
                f"<tbody>{rows(group)}</tbody></table></div>") if group else '<div class="muted">لا يوجد.</div>'
    return wrap(sheet(f"الموظفون ({len(staff)})", table(staff)), sheet(f"المواطنون ({len(citizens)})", table(citizens[-200:])))


def new_password(user_name: str, password: str) -> str:
    return wrap(f'<div class="notice go" role="status"><div class="t">كلمة المرور المؤقتة</div><div><bdi>{esc(user_name)}</bdi> <code style="font-size:1.1em">{esc(password)}</code></div>'
                '<div>أرسلها لصاحب الحساب. تظهر هنا مرة واحدة، وسيُطلب منه تغييرها عند الدخول.</div></div>')
