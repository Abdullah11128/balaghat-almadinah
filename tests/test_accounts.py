"""الحسابات والجلسات والتنبيهات، على الحفظ المحلي وعلى Postgres."""
from datetime import datetime, timedelta

import pytest

from balaghat import demo_accounts
from balaghat.accounts import CITIZEN, STAFF, AccountError, Accounts, Preferences, Throttle, _digest, check_password, hash_password
from balaghat.engine import EnginePolicy, failed_analysis_decision
from balaghat.store import ComplaintStore

from conftest import PASSWORD, add_people, analysis_json

NEW = "another-one-2"
DECISION = failed_analysis_decision(EnginePolicy(0.85, True), "نص", "خطأ").to_dict()
AUTO = {**DECISION, "route": "auto", "urgency": "non_urgent", "priority": "normal"}


def test_password_is_not_stored_as_written():
    stored = hash_password(PASSWORD)
    assert PASSWORD not in stored and stored != hash_password(PASSWORD)
    assert check_password(PASSWORD, stored) and not check_password(PASSWORD + "x", stored) and not check_password(PASSWORD, "") and not check_password("", "a$b")


def test_citizen_registration_and_sign_in(accounts):
    u = accounts.register_citizen(name="  Sara   Ali ", email=" Sara@Example.Test ", password=PASSWORD, language="en")
    assert (u.name, u.email, u.role) == ("Sara Ali", "sara@example.test", "citizen") and Preferences.of(u).language == "en"
    with pytest.raises(AccountError, match="مسجل"):
        accounts.register_citizen(name="Sara", email="SARA@example.test", password=PASSWORD)
    assert accounts.sign_in(CITIZEN, "SARA@example.test", PASSWORD).id == u.id
    with pytest.raises(AccountError, match="غير صحيحة"):
        accounts.sign_in(STAFF, "sara@example.test", PASSWORD)          # حساب المواطن لا يفتح بوابة الموظف


@pytest.mark.parametrize("bad, word", [({"name": "س"}, "الاسم"), ({"email": "not-an-email"}, "بريد"), ({"password": "short"}, "8"), ({"password": "aaaaaaaaaa"}, "سهلة"),
                                       ({"password": "x" * 300}, "طويلة"), ({"email": "a" * 300 + "@x.test"}, "بريد")])
def test_bad_registration_is_refused(accounts, bad, word):
    with pytest.raises(AccountError, match=word):
        accounts.register_citizen(**{"name": "Sara", "email": "s@example.test", "password": PASSWORD, **bad})
    assert accounts.store.users() == []


def test_same_email_can_be_citizen_and_staff(accounts):
    admin = accounts.create_first_admin(accounts.setup_code, name="Mona", email="m@example.test", password=PASSWORD)
    citizen = accounts.register_citizen(name="Mona", email="m@example.test", password=NEW)
    assert accounts.sign_in(STAFF, "m@example.test", PASSWORD).id == admin.id and accounts.sign_in(CITIZEN, "m@example.test", NEW).id == citizen.id


def test_first_admin_needs_the_code_and_happens_once(accounts):
    code = accounts.setup_code
    for wrong in ("", "x", code + "x", "رمز"):
        with pytest.raises(AccountError, match="رابط الإعداد"):
            accounts.create_first_admin(wrong, name="Mona", email="m@example.test", password=PASSWORD)
    assert accounts.create_first_admin(code, name="Mona", email="m@example.test", password=PASSWORD).role == "admin"
    assert accounts.setup_code == "" and Accounts(accounts.store).setup_code == ""
    for attempt in (code, ""):
        with pytest.raises(AccountError):
            accounts.create_first_admin(attempt, name="Eve", email="e@example.test", password=PASSWORD)
    assert len(accounts.store.users()) == 1


def test_sessions_belong_to_one_portal_and_expire(accounts):
    people = add_people(accounts.store)
    token = accounts.open_session(people["citizen"])
    assert accounts.session(CITIZEN, token).id == people["citizen"].id and accounts.session(STAFF, token) is None
    assert accounts.session(CITIZEN, None) is None and accounts.session(CITIZEN, "forged") is None
    accounts.sign_out(token)
    assert accounts.session(CITIZEN, token) is None
    accounts.store.add_session(_digest("old"), people["citizen"].id, datetime.now() - timedelta(seconds=1))
    assert accounts.session(CITIZEN, "old") is None


def test_repeated_wrong_passwords_are_stopped(accounts):
    people, now = add_people(accounts.store), [0.0]
    accounts.failures = Throttle(5, 300, now=lambda: now[0])
    for _ in range(5):
        with pytest.raises(AccountError, match="غير صحيحة"):
            accounts.sign_in(CITIZEN, people["citizen"].email, "wrong", "1.1.1.1")
    with pytest.raises(AccountError, match="محاولات كثيرة"):
        accounts.sign_in(CITIZEN, people["citizen"].email, PASSWORD, "1.1.1.1")
    assert accounts.sign_in(CITIZEN, people["other"].email, PASSWORD, "1.1.1.1")       # لا يتوقف بقية المستخدمين
    now[0] = 301
    assert accounts.sign_in(CITIZEN, people["citizen"].email, PASSWORD, "1.1.1.1")


def test_staff_accounts_are_managed_by_the_admin_only(accounts):
    people = add_people(accounts.store)
    admin, employee, citizen = people["admin"].id, people["employee"].id, people["citizen"].id
    for who in (employee, citizen, None, "nobody"):
        for action in (lambda: accounts.add_staff(who, name="New", email="n@example.test", role="admin"), lambda: accounts.reset_password(who, admin),
                       lambda: accounts.set_active(who, admin, False), lambda: accounts.set_role(who, employee, "admin"), lambda: accounts.require_admin(who)):
            with pytest.raises(AccountError):
                action()
    user, temporary = accounts.add_staff(admin, name="New", email="n@example.test", role="employee")
    assert user.must_change_password and temporary not in user.password_hash
    token = accounts.open_session(accounts.sign_in(STAFF, "n@example.test", temporary))
    with pytest.raises(AccountError, match="مختلفة"):
        accounts.change_password(user.id, temporary, temporary)
    accounts.change_password(user.id, temporary, NEW, keep_token=token)
    assert not accounts.session(STAFF, token).must_change_password and accounts.sign_in(STAFF, "n@example.test", NEW)
    with pytest.raises(AccountError, match="بهذا البريد"):
        accounts.add_staff(admin, name="New", email="n@example.test", role="employee")
    with pytest.raises(AccountError, match="بين موظف ومدير"):
        accounts.set_role(admin, citizen, "admin")                       # لا يتحول حساب مواطن إلى موظف


def test_suspending_and_resetting_end_open_sessions(accounts):
    people = add_people(accounts.store)
    admin, employee = people["admin"].id, people["employee"]
    token = accounts.open_session(employee)
    assert accounts.session(STAFF, token)
    accounts.set_active(admin, employee.id, False)
    assert accounts.session(STAFF, token) is None
    with pytest.raises(AccountError, match="موقوف"):
        accounts.sign_in(STAFF, employee.email, PASSWORD)
    accounts.set_active(admin, employee.id, True)
    assert accounts.session(STAFF, token) is None and accounts.sign_in(STAFF, employee.email, PASSWORD)
    token = accounts.open_session(employee)
    temporary = accounts.reset_password(admin, employee.id)
    assert accounts.session(STAFF, token) is None and accounts.sign_in(STAFF, employee.email, temporary).must_change_password


def test_there_is_always_an_active_admin(accounts):
    people = add_people(accounts.store)
    admin, employee = people["admin"].id, people["employee"].id
    for action in (lambda: accounts.set_active(admin, admin, False), lambda: accounts.set_role(admin, admin, "employee")):
        with pytest.raises(AccountError, match="بنفسك"):
            action()
    for change in ({"active": False}, {"role": "employee"}):
        with pytest.raises(ValueError, match="مدير واحد"):
            accounts.store.update_user(admin, **change)
    accounts.set_role(admin, employee, "admin")
    assert accounts.set_role(employee, admin, "employee").role == "employee"


def test_changing_the_password_signs_out_other_devices(accounts):
    u = add_people(accounts.store)["citizen"]
    here, elsewhere = accounts.open_session(u), accounts.open_session(u)
    assert accounts.session(CITIZEN, here) and accounts.session(CITIZEN, elsewhere)
    with pytest.raises(AccountError, match="الحالية"):
        accounts.change_password(u.id, "wrong-one", NEW, keep_token=here)
    accounts.change_password(u.id, PASSWORD, NEW, keep_token=here)
    assert accounts.session(CITIZEN, here) and accounts.session(CITIZEN, elsewhere) is None


def test_preferences_are_kept_and_checked(accounts):
    u = add_people(accounts.store)["citizen"]
    accounts.save_prefs(u.id, theme="dark", font="large")
    accounts.save_prefs(u.id, language="en", address="شارع الورد 12")
    p = Preferences.of(accounts.user(u.id))
    assert (p.theme, p.font, p.language, p.address) == ("dark", "large", "en", "شارع الورد 12")
    for bad in ({"theme": "pink"}, {"font": "<b>"}, {"address": "x" * 301}):
        with pytest.raises(AccountError):
            accounts.save_prefs(u.id, **bad)


# ------------------------------------------------------------------ بلاغات المواطن والتنبيهات
def test_citizen_sees_only_their_reports_and_public_events(store):
    people = add_people(store)
    mine = store.add(text="حفرة", source="form", decision=DECISION, citizen_id=people["citizen"].id, conversation="كلامي")
    store.add(text="لغيري", source="form", decision=DECISION, citizen_id=people["other"].id)
    store.add(text="بلا صاحب", source="form", decision=DECISION)
    store.employee_update(mine.id, department="الإنارة", urgency="urgent", status="in_progress", note="ملاحظة سرية", reply="وصل الفريق", by="Khalid")
    (c, steps), = store.for_citizen(people["citizen"].id)
    assert c.id == mine.id and [(e["action"], e["detail"]) for e in steps] == [("submitted", "نموذج"), ("status", "in_progress"), ("reply", "وصل الفريق")]
    assert all(set(e) == {"at", "action", "detail"} for e in steps) and "سرية" not in str(steps)
    assert {e["actor"] for e in store.events(mine.id)} == {"", "Khalid"}


def kinds(store, user) -> list[str]:
    return [n["kind"] for n in store.notifications(user.id)]


def test_notifications_reach_the_right_people(store):
    people = add_people(store)
    c = store.add(text="حفرة", source="form", decision=DECISION, citizen_id=people["citizen"].id)
    store.add(text="سلك", source="form", decision={**DECISION, "urgency": "urgent"})
    store.add(text="وُجّه آليًا", source="form", decision=AUTO, analysis=analysis_json())
    store.add(text="عينة", source="dataset", source_ref="R1", decision=DECISION)
    assert kinds(store, people["employee"]) == kinds(store, people["admin"]) == ["urgent", "review"] and kinds(store, people["citizen"]) == []
    store.employee_update(c.id, department="الإنارة", urgency="urgent", status="closed", reply="تم الإصلاح")
    assert kinds(store, people["citizen"]) == ["reply", "status"] and kinds(store, people["other"]) == []
    newest = store.notifications(people["citizen"].id)[0]
    store.mark_seen(people["citizen"].id, newest["id"])
    assert all(n["seen"] for n in store.notifications(people["citizen"].id)) and not any(n["seen"] for n in store.notifications(people["admin"].id))


def test_notification_settings_are_respected(store):
    people = add_people(store)
    store.update_user(people["citizen"].id, prefs=Preferences(notify_status=False).model_dump())
    store.update_user(people["employee"].id, prefs=Preferences(notify_review=False).model_dump())
    c = store.add(text="حفرة", source="form", decision=DECISION, citizen_id=people["citizen"].id)
    store.employee_update(c.id, department="الإنارة", urgency="urgent", status="closed", reply="تم")
    assert kinds(store, people["citizen"]) == ["reply"] and kinds(store, people["employee"]) == [] and kinds(store, people["admin"]) == ["review"]


def test_old_local_database_is_upgraded(tmp_path):
    import sqlite3
    path = tmp_path / "old.db"
    ComplaintStore(path).add(text="قديم", source="form", decision=DECISION)
    with sqlite3.connect(path) as db:                                   # كما كانت قبل الحسابات
        db.executescript("DROP INDEX IF EXISTS complaints_citizen; DROP TABLE users; DROP TABLE sessions; DROP TABLE notifications;")
        for table, column in (("complaints", "citizen_id"), ("events", "actor")):
            for name, in db.execute("SELECT name FROM sqlite_master WHERE type='index' AND tbl_name=? AND sql LIKE ?", (table, f"%{column}%")).fetchall():
                db.execute(f"DROP INDEX {name}")
            db.execute(f"ALTER TABLE {table} DROP COLUMN {column}")
    store = ComplaintStore(path)
    assert store.all()[0].text == "قديم" and store.all()[0].citizen_id is None and store.events(store.all()[0].id)[0]["actor"] == ""
    assert add_people(store)


def test_demo_accounts_sign_in_and_can_be_renewed(accounts, tmp_path):
    other = accounts.register_citizen(name="سارة", email="sara@example.test", password=PASSWORD)
    first = demo_accounts.create(accounts)
    admin = accounts.sign_in("staff", *first["admin"])
    token = accounts.open_session(admin)
    assert (admin.role, admin.must_change_password) == ("admin", False) and accounts.sign_in("citizen", *first["citizen"]).role == "citizen"
    assert accounts.setup_code == ""                                   # وُجد مدير، فتوقف رابط الإعداد
    second = demo_accounts.create(accounts)
    assert second["admin"][1] != first["admin"][1] and accounts.store.session_user(_digest(token)) is None
    with pytest.raises(AccountError):
        accounts.sign_in("staff", *first["admin"])
    assert len(accounts.store.users()) == 3 and accounts.store.user(other.id).password_hash == other.password_hash
    path = demo_accounts.write(second, tmp_path)
    assert all(x in path.read_text(encoding="utf-8") for pair in second.values() for x in pair)
