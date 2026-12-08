"""الواجهة الإنجليزية كاملة: لا تبقى فيها عبارة عربية مصدرها الكود."""
import ast
import html
import re
from pathlib import Path

import pytest

import balaghat
from balaghat import gemini_eval as ev
from balaghat.ai import errors
from balaghat.ai.schemas import LinkAssessment, RepairComparison
from balaghat.data import load_labeled
from balaghat.settings import CostMatrix
from balaghat.similarity import RELATED_DEPARTMENTS
from balaghat.ui import pages, render
from balaghat.ui import staff as staff_ui
from balaghat.ui.citizen import CHAT_EXAMPLES, CitizenHandlers, build_citizen
from balaghat.ui.common import Views
from balaghat.ui.i18n import localize, tr
from balaghat.ui.phrases_en import PATTERNS, PHRASES
from balaghat.ui.staff import ANALYSIS_EXAMPLES, ANY, StaffHandlers, build_staff

from conftest import add_people, analysis_json, as_user, chat_json, image_findings
from test_gemini_eval import COSTS, oracle

ARABIC = re.compile(r"[؀-ۿ]")
ROOT = Path(balaghat.__file__).parent
# كل ما يكتبه Gemini أو المواطن في هذه الاختبارات بالإنجليزية، فأي عربي يبقى هو من الكود
PLAIN = dict(detected_problem="pothole", summary="a pothole", text_evidence=["hole"], department_reason="road surface", urgency_reason="no danger", recommended_action="repair",
             citizen_explanation="We sent it to the roads team.")


def left(fragment: str) -> list[str]:
    """النصوص العربية الباقية في قطعة HTML، في المتن وفي الخصائص."""
    parts = re.split(r"<[^>]*>", fragment) + re.findall(r'(?:title|alt|aria-label|placeholder|data-title)="([^"]*)"', fragment)
    return [html.unescape(p).strip() for p in parts if ARABIC.search(p)]


def test_phrases_are_complete_english():
    assert not [v for v in PHRASES.values() if ARABIC.search(v)] and all(v for v in PHRASES.values())
    for pattern, english in PATTERNS:
        assert english.format(*"abcdef") and re.compile(pattern).groups >= len(set(re.findall(r"\{(\d)\}", english))) and not ARABIC.search(english)


def test_arabic_interface_is_untouched():
    for text in ("تسجيل الدخول", '<div dir="rtl">عاجل</div>'):
        assert tr(text, "ar") == text and localize(text, "ar") == text


def test_peoples_words_are_never_changed():
    for text in ("حفرة، والسيارات تنزل فيها", "ملاحظة عن الإنارة", "الشارع مظلم: من أمس"):
        assert tr(text, "en") == text
    assert localize('<div dir="rtl"><b>المكان:</b> &lt;b&gt;شارعنا&lt;/b&gt;</div>', "en") == '<div dir="ltr"><b>Location:</b> &lt;b&gt;شارعنا&lt;/b&gt;</div>'


# ------------------------------------------------------------------ فحص الكود نفسه
# اسم اللغة، وأمثلة يكتبها الناس، ونصوص تُرسل إلى Gemini أو تُقارن بها الأحياء، لا تُعرض كعبارات واجهة
NOT_SHOWN = {"العربية", "أرفقت صورة للمشكلة.", "(صورة سابقة)", "حي ", *ANALYSIS_EXAMPLES, *(x for v in CHAT_EXAMPLES.values() for x in v)}


def written(file: str):
    """عبارات الملف العربية. القيم المتغيرة داخل العبارة يحل محلها رقم."""
    tree = ast.parse((ROOT / file).read_text(encoding="utf-8"))
    docs = {id(n.body[0].value) for n in ast.walk(tree) if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and isinstance(n.body[0], ast.Expr)}
    inside = {id(x) for n in ast.walk(tree) if isinstance(n, ast.JoinedStr) for v in n.values for x in ([v] if isinstance(v, ast.Constant) else [])}
    for n in ast.walk(tree):
        if id(n) in docs or id(n) in inside:
            continue
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and ARABIC.search(n.value):
            yield n.value
        elif isinstance(n, ast.JoinedStr):
            text = "".join(v.value if isinstance(v, ast.Constant) else "7" for v in n.values)
            if ARABIC.search(text):
                yield text


@pytest.mark.parametrize("file", ["ui/citizen.py", "ui/staff.py", "ui/common.py", "ui/pages.py", "web.py", "accounts.py", "ai/images.py"])
def test_every_phrase_in_the_interface_code_is_translated(file):
    found = [x for x in written(file) if x not in NOT_SHOWN and "document.cookie" not in x and left(localize(x, "en"))]
    assert found == []


def test_all_error_messages_are_translated():
    kinds = [e for e in vars(errors).values() if isinstance(e, type) and issubclass(e, errors.GeminiError)]
    assert len(kinds) > 8
    for kind in kinds:
        assert left(localize(render.error(kind("x")), "en")) == []
    tree = ast.parse((ROOT / "cloud.py").read_text(encoding="utf-8"))
    raised = [x.value for n in ast.walk(tree) if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "StorageError" for x in n.args if isinstance(x, ast.Constant)]
    # تظهر في نافذة التشغيل فقط: أمر فحص الربط وقراءة .env عند البدء
    only_in_terminal = ("لم تعد قاعدة البيانات النص كما كُتب", "الصورة التي عادت من Supabase تختلف عن المرفوعة", "رابط قاعدة البيانات غير صحيح",
                        "انسخ SUPABASE_DB_URL كما يظهر في زر Connect داخل لوحة Supabase.")
    assert len(raised) > 12 and [x for x in raised if x not in only_in_terminal and ARABIC.search(tr(x, "en"))] == []
    assert all(not ARABIC.search(tr(why, "en")) for why in RELATED_DEPARTMENTS.values())


# ------------------------------------------------------------------ الصفحات كما تُعرض
def labels(node, key=""):
    """نصوص المكوّنات الظاهرة: العناوين والشروح والأزرار وخيارات القوائم، دون قيمها الداخلية."""
    if isinstance(node, dict):
        for k, v in node.items():
            yield from labels(v, k)
    elif isinstance(node, list):
        for v in node:
            yield from labels(v[0] if key == "choices" and isinstance(v, (list, tuple)) else v, key)
    elif isinstance(node, str) and key in ("label", "info", "placeholder", "value", "title", "content", "choices"):
        yield node


@pytest.mark.parametrize("build", [build_citizen, build_staff])
def test_components_are_english(make_desk, build):
    desk, _ = make_desk(analysis_json())
    config = build(desk, "en").get_config_file()
    shown = [x for c in config["components"] if c["type"] != "dataset" for x in labels(c["props"])]
    assert len(shown) > 40 and [x for x in shown if left(localize(x, "en") if "<" in x else x) and x not in NOT_SHOWN] == []


def test_sign_in_pages_are_english():
    made = [pages.login("en", "citizen", error="البريد أو كلمة المرور غير صحيحة."), pages.login("en", "staff"), pages.register("en"), pages.setup("en", "c"),
            pages.password("en", "staff"), pages.closed("en", "citizen", "الخدمة غير متاحة الآن", "حاول بعد قليل.")]
    for page in made:
        assert left(re.sub(r"<(script|style)>.*?</\1>", "", page, flags=re.S)) == ["العربية"]


def test_citizen_pages_are_english(make_desk):
    desk, _ = make_desk(chat_json(stage="ready", reply="ok", complaint_text="pothole", immediate_danger=True), analysis_json(**PLAIN))
    me, h = as_user(add_people(desk.store)["citizen"]), CitizenHandlers(desk, "en")
    _, shown, state = h.chat_add({"text": "pothole", "files": []}, None)
    _, shown, state, panel, *_ = h.chat_reply(state, "", "", me)
    *_, done = h.chat_submit(state, "العليا", "Rose street 12", me)
    made = [panel, done[0], *(m["content"] for m in done[2]), h.hello(me), h.my_cases(me)]
    cid = desk.store.all()[0].id
    for status in ("in_progress", "in_review", "closed", "auto_routed", "pending_analysis"):
        desk.store.employee_update(cid, department="الإنارة", urgency="urgent", status=status, reply=f"reply {status}")
        made.append(h.my_cases(me))
    made += [h.toggle_bell(False, me)[1].value, Views("en").citizen_cases([]), Views("en").notifications([])]
    assert [x for page in made for x in left(page)] == [] and any("Al Olaya" in page for page in made)


def test_staff_pages_are_english(make_desk, photo_bytes, tmp_path, monkeypatch):
    photo = tmp_path / "p.jpg"
    photo.write_bytes(photo_bytes())
    vague = analysis_json(**PLAIN, is_ambiguous=True, alternative_department="الإنارة", recommendation="request_information", missing_information=["problem_description", "location"],
                          department_confidence=0.4, hazards=["wire"])
    seen = analysis_json(**PLAIN, image=image_findings(visible_description="road", visible_issue="hole", limitations="depth", urgency_evidence=["traffic"]),
                         text_image_consistency="inconsistent", consistency_note="")
    desk, _ = make_desk(vague, seen, seen, errors.RateLimited("x"), max_retries=0)
    people = {k: as_user(u) for k, u in add_people(desk.store).items()}
    h, admin, made = StaffHandlers(desk, "en"), people["admin"], []
    monkeypatch.setenv("BALAGHAT_PUBLIC", "1")                           # تنبيه الإعدادات المؤقتة
    made += list(h.analyze("a hole", "", None)) + list(h.analyze("a hole", "العليا", str(photo)))
    c = CitizenHandlers(desk, "en")
    list(c.form_submit("حريق ودخان", "", "", None, people["citizen"]))                    # ترصده قاعدة السلامة
    list(c.form_submit("big hole in the road", "العليا", "Rose street", str(photo), people["citizen"]))
    ids = [x.id for x in desk.store.all()]
    for status in ("closed", "in_progress"):
        for cid in ids:
            made.append(h.save_review(cid, "النظافة", "urgent" if status == "closed" else "non_urgent", status, "check it", "done", people["employee"])[0])
    desk.store.add_followup(ids[0], "", dict(before_description="hole", after_description="flat", same_place="likely", visible_changes=["filled"], status="appears_resolved",
                                             remaining_issues=["paint"], limitations="angle", explanation="looks fixed"))
    desk.store.review_link(*ids[:2], "duplicate", "confirmed", by="Khalid")
    made += [h.complaint(cid)[0] for cid in ids] + [h.complaint(None)[0]]
    for search in ("", "nothing like this"):
        summary, table, _, links, _ = h.board(search, ANY, ANY, ANY, None, None)
        made += [summary, table, links]
    made += [h.accounts_view(None, admin)[0], h.add_staff("New", "n@example.test", "admin", admin)[0], h.status(admin), h.toggle_bell(False, admin)[1].value, h.hello(admin),
             h.status(people["employee"]), h.confirm_link(None, admin), h.delete_sample(), h.save_settings("gemini-x", False, 0.5, True, "auto", 10, 2, 1, 0.5, admin)[0]]
    for relation in ("possible", "unlikely", "insufficient_information"):
        made.append(Views("en").link_assessment(LinkAssessment(explanation="same pipe", relation=relation, what_to_check="the pipe")))
    for status, place in (("partially_resolved", "unlikely"), ("not_resolved", "cannot_determine"), ("cannot_determine", "likely")):
        made.append(Views("en").repair_view(RepairComparison(before_description="hole", after_description="flat", same_place=place, visible_changes=[], status=status,
                                                            remaining_issues=[], limitations="angle", explanation="text"), None, None, "2026-01-01T10:00:00"))
    assert [x for page in made for x in left(page) if x not in ("حريق ودخان", "طريق فيه تلف ظاهر.")] == []


def test_links_and_dashboard_are_english(make_desk):
    desk, _ = make_desk(analysis_json(**PLAIN), analysis_json(**PLAIN), analysis_json(**PLAIN, ) | {"department": "المياه والصرف"})
    for text in ("a big hole in the main road", "a big hole in the main road", "water is leaking from a pipe"):
        desk.submit(text, source="form", district="العليا")
    page = StaffHandlers(desk, "en").board("", ANY, ANY, ANY, None, None)
    assert "Possible duplicates (1)" in page[3] and "Same district" in page[3] and [x for p in (page[0], page[1], page[3]) for x in left(p)] == []


def test_evaluation_pages_are_english(make_desk, make_service, tmp_path, retriever, monkeypatch):
    desk, _ = make_desk(analysis_json())
    h = StaffHandlers(desk, "en")
    monkeypatch.setattr(staff_ui, "OUT_DIR", tmp_path)
    made = [*h.evaluation(), h.lab(10, 2, 1, 0.5, 0.8), h.lab(-1, 2, 1, 0.5, 0.8)]
    service, _ = make_service(handler=oracle(None))
    sample = ev.validation_sample(load_labeled("train"), retriever.template).head(25)
    ev.run_validation(service, COSTS, out_dir=tmp_path, policy_path=tmp_path / "p.json", sample=sample)
    ev.run_test(service, out_dir=tmp_path, policy_path=tmp_path / "p.json", rows=load_labeled("dev").head(30))
    made += [*h.evaluation(), h.lab(10, 2, 1, 0.5, 0.8), h.lab(-1, 2, 1, 0.5, 0.8)]
    assert isinstance(COSTS, CostMatrix) and [x for page in made for x in left(page)] == [] and "Test result" in made[4]
