"""دوال البوابتين: كل دالة تعيد عدد القيم الذي تنتظره المكوّنات، والأخطاء واضحة، والمواطن لا يرى شيئًا من التحليل."""
import inspect
import json

import gradio as gr
import pytest

from balaghat.accounts import Preferences, Throttle
from balaghat.ai.errors import InvalidApiKey, MissingApiKey, RateLimited
from balaghat.ui import staff as staff_ui
from balaghat.ui.citizen import CitizenHandlers, build_citizen
from balaghat.ui.staff import ANY, StaffHandlers, build_staff, work_order

from conftest import FAKE_KEY, PASSWORD, add_people, analysis_json, as_user, chat_json, image_findings

# كلمات لا معنى لها عند المواطن، ولا تظهر في بوابته أبدًا
TECHNICAL = ("Gemini", "gemini", "API", "Supabase", "النموذج ", "المحرك", "الثقة", "العتبة", "تصنيف", "صنّف", "تحليل", "مفتاح", "مسودة", "الاستعجال", "القسم:", ".env")


def last(result):
    return list(result)[-1] if inspect.isgenerator(result) else result


@pytest.fixture
def team(make_desk):
    """مكتب ومعه حسابات جاهزة."""
    def build(*replies, **kw):
        desk, transport = make_desk(*(replies or (analysis_json(),)), **kw)
        return desk, transport, {k: as_user(u) for k, u in add_people(desk.store).items()}
    return build


def test_app_is_local_unless_hosted(monkeypatch):
    import app
    for name in ("BALAGHAT_PUBLIC", "BALAGHAT_PORT", "PORT"):
        monkeypatch.delenv(name, raising=False)
    assert app.address() == ("127.0.0.1", 7860, "http://127.0.0.1:7860")
    monkeypatch.setenv("PORT", "10000")
    assert app.address()[0] == "127.0.0.1"                              # وجود PORT وحده لا يفتح التطبيق للشبكة
    monkeypatch.setenv("BALAGHAT_PUBLIC", "1")
    monkeypatch.setenv("RENDER_EXTERNAL_URL", "https://blg.example.test")
    assert app.address() == ("0.0.0.0", 10000, "https://blg.example.test")
    assert "https://blg.example.test/staff/setup?code=abc" in app.links("https://blg.example.test", "abc") and "setup" not in app.links("x", "")


def test_hosted_app_refuses_to_start_without_supabase(monkeypatch):
    import app
    monkeypatch.setenv("BALAGHAT_PUBLIC", "1")
    monkeypatch.setattr(app.SupabaseConfig, "from_env", classmethod(lambda cls: None))
    monkeypatch.setattr(app.uvicorn, "run", lambda *a, **k: pytest.fail("started"))
    with pytest.raises(SystemExit, match="Supabase"):
        app.main()


@pytest.mark.parametrize("key", [FAKE_KEY, ""])
@pytest.mark.parametrize("lang", ["ar", "en"])
def test_portals_build_without_sending_requests(make_desk, key, lang):
    desk, t = make_desk(analysis_json(), api_key=key)
    assert build_citizen(desk, lang) and build_staff(desk, lang) and t.calls == []


SETTINGS_CALLS = {"hello": (), "load_settings": (), "toggle_bell": (False,), "bell": (0, False), "save_look": ("dark", "large"), "save_language": ("en",),
                  "save_alerts": (True, False), "save_desktop": (False,), "save_name": ("Sara Ali",)}
CITIZEN_CALLS = {"chat_add": ({"text": "", "files": []}, None), "chat_reply": (None, "", ""), "chat_reset": (), "chat_submit": (None, "", ""),
                 "form_submit": ("حفرة", "النرجس", "", None), "use_saved_address": (), "save_address": ("", ""), "my_cases": ()}
STAFF_CALLS = {"analyze": ("حفرة", "", None), "board": ("", ANY, ANY, ANY, None, None), "complaint": (None,), "clear_drafts": (), "suggest_reply": (None,),
               "save_review": (None, None, None, None, "", ""), "reanalyze": (None,), "compare": (None, None), "confirm_link": (None,), "dismiss_link": (None,),
               "ask_link": (None,), "delete_sample": (), "evaluation": (), "lab": (10, 2, 1, 0.5, 0.8), "admin_tabs": (), "accounts_view": (None,),
               "add_staff": ("New", "n@example.test", "employee"), "reset_password": (None,), "toggle_active": (None,), "toggle_role": (None,),
               "status": (), "test_connection": (), "save_settings": ("gemini-x", True, 0.9, True, "auto", 10, 2, 1, 0.5)}


@pytest.mark.parametrize("build, handlers, calls, who", [(build_citizen, CitizenHandlers, CITIZEN_CALLS, "citizen"), (build_staff, StaffHandlers, STAFF_CALLS, "admin")])
def test_every_handler_matches_its_outputs(team, build, handlers, calls, who):
    desk, _, people = team()
    demo, h, calls, checked = build(desk), handlers(desk), {**calls, **SETTINGS_CALLS}, set()
    skipped = {"import_sample", "save_password"}                        # لهما اختبار مستقل
    for f in demo.fns.values():
        name = getattr(f.fn, "__name__", "") if f.fn else ""
        if not name or name in skipped or not hasattr(h, name):
            continue
        method = getattr(h, name)
        needs_request = "request" in inspect.signature(method).parameters
        out = method(*calls[name], *([people[who]] if needs_request else []))
        for value in (out if inspect.isgenerator(out) else [out]):
            n = len(value) if isinstance(value, tuple) else 0 if value is None and not f.outputs else 1
            assert n == len(f.outputs), name
        assert len(f.inputs) == len(calls[name]), name
        checked.add(name)
    assert checked == set(calls)


# ------------------------------------------------------------------ المواطن
READY = chat_json(stage="ready", reply="جاهز، اضغط إرسال", complaint_text="حفرة كبيرة داخل مسار السيارات", district="حي النرجس", location_text="قدام المدرسة", missing_information=[])


def talk(h, state, text, district="", address=""):
    _, shown, state = h.chat_add({"text": text, "files": []}, state)
    assert shown[-1]["content"] == text
    return h.chat_reply(state, district, address, as_user(h.desk.store.user_by_email("citizen@example.test", citizen=True)))


def test_chat_conversation_then_submit(team):
    desk, _, people = team(chat_json(), READY, analysis_json())
    h = CitizenHandlers(desk)
    _, _, state, panel, *_ = talk(h, h.new_chat(), "فيه مشكلة عندنا بالشارع")
    assert "جاهز للإرسال" not in panel and 'class="ok"' not in panel
    _, shown, state, panel, district, address = talk(h, state, "حفرة كبيرة داخل المسار بحي النرجس قدام المدرسة")
    assert [m["role"] for m in shown] == ["assistant", "user", "assistant", "user", "assistant"]
    assert "جاهز للإرسال" in panel and (district, address) == ("النرجس", "قدام المدرسة")
    receipt, state, shown, _, district, address = last(h.chat_submit(state, district, address, people["citizen"]))
    assert district == address == ""                                    # لا ينتقل المكان إلى البلاغ التالي
    c, = desk.store.all()
    assert f"استلمنا بلاغك برقم {c.id}" in receipt and state["draft"] is None
    assert (c.source, c.citizen_id, c.district, c.location) == ("chat", people["citizen"].username, "النرجس", "قدام المدرسة")


def test_one_citizen_cannot_use_up_the_service(team):
    desk, t, people = team(chat_json(), chat_json(), analysis_json())
    desk.accounts.messages, desk.accounts.reports = Throttle(1, 3600), Throttle(1, 3600)
    h = CitizenHandlers(desk)
    state = talk(h, h.new_chat(), "حفرة")[2]
    box, shown, *_ = talk(h, state, "حفرة ثانية")
    assert "حاول بعد ساعة" in shown[-1]["content"] and box.value["text"] == "حفرة ثانية" and len(t.calls) == 1
    desk.accounts.reports.hit(people["citizen"].username)
    assert "حاول بعد ساعة" in last(h.form_submit("حفرة", "", "", None, people["citizen"]))[0] and desk.store.all() == [] and len(t.calls) == 1


def test_assistant_never_replaces_a_typed_address(team):
    desk, _, _ = team(READY, {**READY, "location_text": "قدام البقالة"}, READY)
    h = CitizenHandlers(desk)
    _, _, state, _, district, address = talk(h, h.new_chat(), "حفرة", "العليا", "شارع الورد 12")
    assert isinstance(district, dict) and isinstance(address, dict)      # gr.skip: ما كتبه المواطن باقٍ
    _, _, state, _, district, address = talk(h, state, "لا، قدام البقالة")
    assert (district, address) == ("النرجس", "قدام البقالة")
    _, _, state, _, district, address = talk(h, state, "رجعت المدرسة", district, address)
    assert isinstance(district, dict) and address == "قدام المدرسة"      # ما عبّأه المساعد بنفسه يحدّثه


def test_form_clears_after_saving_and_keeps_input_on_error(team):
    desk, _, people = team()
    h, me = CitizenHandlers(desk), people["citizen"]
    receipt, *fields = last(h.form_submit("حفرة", "النرجس", "شارع الورد، مبنى 12", None, me))
    assert "استلمنا بلاغك" in receipt and fields == ["", "", "", None] and desk.store.all()[0].location == "شارع الورد، مبنى 12"
    message, *fields = last(h.form_submit("", "النرجس", "شارع الورد", None, me))                   # ضغطة ثانية بعد التفريغ
    assert "اكتب وصف المشكلة" in message and len(desk.store.all()) == 1 and all(isinstance(f, dict) for f in fields)


def test_saved_address_is_added_with_one_click(team):
    desk, _, people = team()
    h, me = CitizenHandlers(desk), people["citizen"]
    assert all(isinstance(x, dict) for x in h.use_saved_address(me))
    h.save_address("العليا", " شارع الورد 12 ", me)
    assert h.use_saved_address(me) == ("العليا", "شارع الورد 12") and all(isinstance(x, dict) for x in h.use_saved_address(people["other"]))


@pytest.mark.parametrize("error", [RateLimited("x"), InvalidApiKey("x"), MissingApiKey("x"), RuntimeError("boom")])
def test_ai_failure_is_invisible_to_the_citizen(team, error):
    desk, _, people = team(error, max_retries=0)
    h, me = CitizenHandlers(desk), people["citizen"]
    _, shown, state, *_ = talk(h, h.new_chat(), "فيه حفرة")
    assert "المساعد غير متاح الآن" in shown[-1]["content"] and state["turns"] == []
    pages = [shown[-1]["content"], last(h.form_submit("حفرة", "العليا", "", None, me))[0], h.my_cases(me)]
    assert not [w for w in TECHNICAL if w in " ".join(pages)]
    if not isinstance(error, RuntimeError):                             # خطأ الخدمة لا يضيّع البلاغ، بل يصل الموظف
        assert "استلمنا بلاغك" in pages[1] and desk.store.all()[0].status == "pending_analysis"


def test_citizen_portal_has_no_technical_words(team):
    desk, _, people = team(READY, analysis_json(urgency="urgent", recommendation="human_review", hazards=["صعق"]))
    h, me = CitizenHandlers(desk), people["citizen"]
    _, _, state, panel, district, address = talk(h, h.new_chat(), "حفرة")
    receipt = last(h.chat_submit(state, district, address, me))[0]
    cid = desk.store.all()[0].id
    desk.store.employee_update(cid, department="الإنارة", urgency="urgent", status="in_progress", note="ملاحظة داخلية", reply="وصل الفريق", by="Khalid")
    cases, bell = h.my_cases(me), h.toggle_bell(False, me)[1]
    everything = " ".join([panel, receipt, cases, str(bell), h.hello(me), json.dumps(build_citizen(desk).get_config_file(), ensure_ascii=False, default=str)])
    assert not [w for w in TECHNICAL if w in everything]
    assert "وصل الفريق" in cases and "قيد المعالجة" in cases and "Khalid" not in cases and "ملاحظة داخلية" not in cases
    assert "الطرق والحفريات" not in cases and cid in cases and cid not in h.my_cases(people["other"])


def test_danger_notice_is_kept(team):
    desk, _, _ = team({**READY, "immediate_danger": True})
    h = CitizenHandlers(desk)
    assert "911" in talk(h, h.new_chat(), "سلك مكشوف")[3]


# ------------------------------------------------------------------ الإعدادات والتنبيهات
def test_settings_are_saved_per_account(team):
    desk, _, people = team()
    h, me = CitizenHandlers(desk), people["citizen"]
    h.save_look("dark", "xlarge", me)
    h.save_language("en", me)
    h.save_alerts(False, True, me)
    assert h.save_desktop(True, me) is True
    p = Preferences.of(desk.store.user(me.username))
    assert (p.theme, p.font, p.language, p.notify_status, p.notify_reply, p.desktop) == ("dark", "xlarge", "en", False, True, True)
    assert Preferences.of(desk.store.user(people["other"].username)) == Preferences()
    with pytest.raises(gr.Error):
        h.save_look("pink", "normal", me)
    assert "Sara Ali" in h.save_name("Sara Ali", me)
    with pytest.raises(gr.Error, match="غير متطابقتين"):
        h.save_password(PASSWORD, "another-one-2", "different", me)
    assert h.save_password(PASSWORD, "another-one-2", "another-one-2", me) == ("", "", "")


def test_bell_counts_and_clears(team):
    desk, _, people = team(RateLimited("x"), max_retries=0)
    list(CitizenHandlers(desk).form_submit("حفرة", "", "", None, people["citizen"]))
    h, me = StaffHandlers(desk), people["employee"]
    button, _, data, newest = h.bell(None, False, me)
    assert "(1)" in button.value and 'data-blg-new="' in data and newest > 0
    assert "ينتظر المراجعة" in h.toggle_bell(False, me)[1].value
    button, _, data, _ = h.bell(newest, False, me)
    assert "(" not in button.value and data == ""


# ------------------------------------------------------------------ الموظف
def test_review_with_reply_reaches_the_citizen(team):
    desk, _, people = team()
    list(CitizenHandlers(desk).form_submit("حفرة", "العليا", "شارع الورد", None, people["citizen"]))
    h, c = StaffHandlers(desk), desk.store.all()[0]
    page, department, urgency, status = h.complaint(c.id)
    assert "Sara" in page and "citizen@example.test" in page and (department, urgency, status) == ("الطرق والحفريات", "non_urgent", "auto_routed")
    assert h.suggest_reply(c.id) == analysis_json()["citizen_explanation"]
    message, note, reply = h.save_review(c.id, department, urgency, "closed", "للفريق فقط", "تم الإصلاح", people["employee"])
    assert "وصل ردك إلى المواطن" in message and note == reply == ""
    page = h.complaint(c.id)[0]
    assert "Khalid" in page and "للفريق فقط" in page and "تم الإصلاح" in CitizenHandlers(desk).my_cases(people["citizen"])


def test_reply_without_an_owner_is_refused(team):
    desk, _, people = team()
    c = desk.submit("حفرة", source="form").complaint
    h = StaffHandlers(desk)
    assert "غير مرتبط بحساب" in h.save_review(c.id, "الإنارة", "urgent", "closed", "", "رد", people["employee"])[0]
    assert desk.store.get(c.id).status != "closed" and "حُفظت" in h.save_review(c.id, "الإنارة", "urgent", "closed", "", "", people["employee"])[0]


def test_work_order_puts_urgent_waiting_reports_first(team):
    desk, *_ = team(analysis_json(), analysis_json(urgency="urgent"), analysis_json(is_ambiguous=True))
    auto, urgent, waiting = (desk.submit(t, source="form", district="العليا").complaint for t in ("بلاغ أ", "بلاغ ب", "بلاغ ج"))
    assert [c.id for c in sorted(desk.store.all(), key=work_order)] == [urgent.id, waiting.id, auto.id]
    h = StaffHandlers(desk)
    assert h.board("", ANY, ANY, ANY, None, None)[2].value == urgent.id
    for filters, only in ((("", ANY, "urgent", ANY), urgent), (("", ANY, ANY, "auto_routed"), auto), (("بلاغ ج", ANY, ANY, ANY), waiting)):
        table = h.board(*filters, None, None)[1]
        assert only.id in table and "1 من 3 بلاغ" in table


def test_admin_functions_refuse_employees(team):
    desk, t, people = team()
    h, employee = StaffHandlers(desk), people["employee"]
    target = people["citizen"].username
    before = desk.settings
    answers = [h.accounts_view(None, employee)[0], h.add_staff("New", "n@example.test", "admin", employee)[0], h.reset_password(target, employee), h.toggle_active(target, employee),
               h.toggle_role(target, employee), h.status(employee), last(h.test_connection(employee)), h.save_settings("gemini-x", True, 0.1, False, "ar", 1, 1, 1, 1, employee)[0]]
    assert all("للمدير فقط" in a for a in answers) and t.calls == [] and desk.settings == before and len(desk.store.users()) == 4
    assert [tab.visible for tab in h.admin_tabs(employee)] == [False, False] and [tab.visible for tab in h.admin_tabs(people["admin"])] == [True, True]


def test_admin_manages_accounts(team):
    desk, _, people = team()
    h, admin, uid = StaffHandlers(desk), people["admin"], people["employee"].username
    message, name, email = h.add_staff("Huda", "huda@example.test", "employee", admin)
    assert "كلمة المرور المؤقتة" in message and name == email == "" and desk.store.user_by_email("huda@example.test", citizen=False).must_change_password
    assert "أُوقف" in h.toggle_active(uid, admin) and not desk.store.user(uid).active and "مفعّل الآن" in h.toggle_active(uid, admin)
    assert "مديرًا" in h.toggle_role(uid, admin) and "بنفسك" in h.toggle_active(admin.username, admin) and "اختر حسابًا" in h.reset_password(None, admin)
    table, pick = h.accounts_view(uid, admin)
    assert "huda@example.test" in table and "password" not in table and "scrypt" not in table and pick.value == uid


def test_analysis_with_image_shows_conflict(team, photo_bytes, tmp_path):
    p = tmp_path / "x.jpg"
    p.write_bytes(photo_bytes())
    desk, *_ = team(analysis_json(image=image_findings(visible_issue="تلف <b>أسفلت</b>"), text_image_consistency="inconsistent", consistency_note="الصورة لحاوية نفايات."))
    page = last(StaffHandlers(desk).analyze("حفرة", "النرجس", str(p)))
    assert "غير متطابقين" in page and "الصورة لحاوية نفايات." in page and "متعددة الوسائط" in page and "<b>أسفلت</b>" not in page


def test_errors_are_clear_and_never_show_the_key(team):
    desk, _, people = team(InvalidApiKey(f"bad {FAKE_KEY}"), max_retries=0)
    h, admin = StaffHandlers(desk), people["admin"]
    for page in (last(h.analyze("حفرة", "", None)), last(h.test_connection(admin)), h.status(admin)):
        assert FAKE_KEY not in page
    assert "غير صالح" in last(h.analyze("حفرة", "", None)) and "aistudio.google.com" in last(h.analyze("حفرة", "", None))
    assert "يلزم نص أو صورة" in last(h.analyze("  ", "", None))


def test_missing_key_shows_setup_steps_to_staff(team):
    desk, _, people = team(api_key="")
    h = StaffHandlers(desk)
    assert "GEMINI_API_KEY" in h.status(people["admin"]) and "غير موجود" in h.status(people["admin"]) and "GEMINI_API_KEY" in last(h.analyze("حفرة", "", None))


def test_evaluation_page_has_no_numbers_before_running(team, monkeypatch, tmp_path):
    monkeypatch.setattr(staff_ui, "OUT_DIR", tmp_path)
    page, baseline = StaffHandlers(team()[0]).evaluation()
    assert "لم يُشغّل تقييم Gemini بعد" in page and "%" not in page
    assert "النموذج الأساسي" in baseline and "Gemini (" not in baseline


def test_names_and_texts_are_escaped(team):
    desk, _, people = team(analysis_json(text_evidence=[]))
    bad = "<img src=x onerror=alert(1)>"
    desk.store.update_user(people["citizen"].username, name=bad)
    list(CitizenHandlers(desk).form_submit(bad, "", bad, None, people["citizen"]))
    cid = desk.store.all()[0].id
    desk.store.employee_update(cid, department="الإنارة", urgency="urgent", status="closed", note=bad, reply=bad, by=bad)
    for lang in ("ar", "en"):
        h, c = StaffHandlers(desk, lang), CitizenHandlers(desk, lang)
        me = people["citizen"]
        pages = [h.complaint(cid)[0], h.board("", ANY, ANY, ANY, None, None)[1], h.accounts_view(None, people["admin"])[0], c.my_cases(me), c.hello(me), c.toggle_bell(False, me)[1].value]
        desk.store.mark_seen(me.username, 10**6)
        assert all("<img" not in p for p in pages)
