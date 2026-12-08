"""بوابة الموظف: لوحة البلاغات، ومركز التحليل، والتقييم. ويضيف المدير الحسابات وإعدادات النظام.

لا يوجد هنا أي منطق تصنيف أو قرار، بل ربط المكوّنات بمسار البلاغ.
"""
from __future__ import annotations

import json
import logging
import os

os.environ.setdefault("GRADIO_ANALYTICS_ENABLED", "False")

import gradio as gr  # noqa: E402

from ..accounts import STAFF, AccountError  # noqa: E402
from ..ai.schemas import ComplaintAnalysis  # noqa: E402
from ..ai.service import MAX_TEXT_CHARS  # noqa: E402
from ..config import DEPARTMENTS, REPORTS_DIR  # noqa: E402
from ..engine import URGENCY_AR  # noqa: E402
from ..gemini_eval import OUT_DIR, choose_threshold, load_results, threshold_table  # noqa: E402
from ..settings import SUGGESTED_MODELS, CostMatrix, RuntimeSettings, is_public  # noqa: E402
from ..similarity import group_links  # noqa: E402
from ..store import STATUS_AR, Complaint, StorageError, dashboard_stats  # noqa: E402
from ..text import normalize_arabic  # noqa: E402
from ..workflow import AnalysisBundle, ComplaintDesk  # noqa: E402
from .common import PortalHandlers, load_image, portal_header, settings_tab  # noqa: E402
from .render import ROLE_AR  # noqa: E402

log = logging.getLogger("balaghat.ui")

ANY = ""
# أمثلة من ملف التدريب فقط
ANALYSIS_EXAMPLES = [
    "سلك كهرب مكشوف طالع من عمود الإنارة بحي النرجس",
    "الحاوية مليانة والنفايات على الأرض بحي العليا بليز بسرعة 😡",
    "الأسفلت متكسر ومليان تشققات بالشارع العام في الربوة والسيارات قاعدة تنحرف عشانه",
    "أبي أجدد جوازي وش الإجراءات",
]
PICK_FIRST = "اختر بلاغًا أولًا."


def work_order(c: Complaint) -> tuple:
    """ترتيب العمل: ما ينتظر المراجعة أولًا، والعاجل منه في المقدمة، ثم الأحدث."""
    waiting = c.status in ("pending_analysis", "in_review")
    return not waiting, ("urgent", "uncertain", "non_urgent").index(c.final_urgency) if waiting else 0, -c.created_at.timestamp()


class StaffHandlers(PortalHandlers):
    """كل دالة هنا تعيد عدد قيم يساوي عدد المخرجات المربوطة بها في build_staff."""

    portal = STAFF

    def _fail(self, exc: Exception) -> str:
        if not isinstance(exc, (ValueError, KeyError)) and not hasattr(exc, "title_ar"):
            log.exception("unexpected interface error")
        return self.ui.error(exc)

    def _done(self, title: str, body: str = "", tone: str = "go") -> str:
        return self.ui.wrap(self.ui.notice(title, body, tone))

    # ------------------------------------------------------------------ مركز التحليل
    def _show(self, b: AnalysisBundle) -> str:
        r = b.result
        notes = ["من الذاكرة المؤقتة دون طلب جديد." if r.cached else f"زمن الرد {r.latency_ms / 1000:.1f} ثانية."]
        if r.dropped_quotes:
            notes.append(f"حُذف {r.dropped_quotes} اقتباس لم يوجد حرفيًا في النص.")
        return self.ui.analysis_view(r.analysis, b.decision, b.quality, text=b.text, model=r.model, footnote=" ".join(map(self.t, notes)),
                                     examples=[{"text": e.text, "department": e.department, "urgent": e.urgent} for e in r.examples])

    def analyze(self, text, district, image_path):
        yield self.ui.loading("يقرأ Gemini البلاغ…")
        try:
            yield self._show(self.desk.analyze((text or "").strip()[:MAX_TEXT_CHARS], district=district or "", image=load_image(image_path)))
        except Exception as exc:  # noqa: BLE001
            yield self._fail(exc)

    # ------------------------------------------------------------------ لوحة الموظف
    def board(self, search, department, urgency, status, selected, selected_link):
        """المخرجات: الملخص، الجدول، قائمة البلاغات، المكرر والمترابط، قائمة الارتباطات."""
        try:
            rows, reviews = sorted(self.desk.store.all(), key=work_order), self.desk.store.link_reviews()
            links = self.desk.links(rows=rows)
        except Exception as exc:  # noqa: BLE001
            return (self._fail(exc), *(gr.skip(),) * 4)
        groups = group_links([x for x in links if x.kind == "duplicate"])
        q = normalize_arabic(search or "")
        found = [c for c in rows
                 if (not q or q in normalize_arabic(f"{c.text} {c.district} {c.location}") or (search or "").strip().lower() in c.id.lower())
                 and (department or c.final_department) == c.final_department and (urgency or c.final_urgency) == c.final_urgency
                 and (status or c.status) == c.status]
        choices = [(f"{c.id}  {c.text[:60] or self.t('صورة دون نص')}", c.id) for c in rows]
        ids = [c.id for c in rows]
        link_choices = [(f"{x.a} + {x.b} ({self.t('مكرر' if x.kind == 'duplicate' else 'مترابط')})", f"{x.a}|{x.b}|{x.kind}") for x in links]
        link_values = [v for _, v in link_choices]
        return (self.ui.dashboard(dashboard_stats(rows), len(groups)), self.ui.complaints_table(found, len(rows)),
                gr.Dropdown(choices=choices, value=selected if selected in ids else (ids[0] if ids else None)),
                self.ui.links_view(links, {c.id: c for c in rows}, groups, reviews),
                gr.Dropdown(choices=link_choices, value=selected_link if selected_link in link_values else (link_values[0] if link_values else None)))

    def complaint(self, cid):
        """المخرجات: التفاصيل، القسم، الاستعجال، الحالة."""
        try:
            c = self.desk.store.get(cid) if cid else None
            if c is None:
                return self._done("لا يوجد بلاغ مختار", "تظهر البلاغات في القائمة بعد إرسالها.", "info"), None, None, None
            follow = [(f, self._photo(f["image_path"])) for f in self.desk.store.followups(cid)]
            owner = self.desk.store.user(c.citizen_id) if c.citizen_id else None
            html = self.ui.complaint_detail(c, self.desk.store.events(cid), self._photo(c.image_path), follow, owner)
        except Exception as exc:  # noqa: BLE001
            return self._fail(exc), None, None, None      # لا تبقى قيم بلاغ سابق في الحقول فتُحفظ على هذا البلاغ
        return html, c.final_department or None, c.final_urgency, c.status

    def _photo(self, name: str) -> bytes | None:
        """صورة تعذّر تحميلها لا تمنع عرض البلاغ نفسه."""
        try:
            return self.desk.images.load(name)
        except StorageError:
            return None

    def clear_drafts(self):
        """رد أو ملاحظة كُتبت لبلاغ لا تنتقل إلى بلاغ آخر."""
        return "", "", "", None

    def suggest_reply(self, cid):
        """الشرح الذي كتبه Gemini عند تحليل البلاغ، ليعدّله الموظف قبل إرساله. بلا طلب جديد."""
        c = self.desk.store.get(cid) if cid else None
        if c is None or not c.analysis:
            gr.Warning(self.t("لا يوجد تحليل لهذا البلاغ بعد."))
            return gr.skip()
        return ComplaintAnalysis.model_validate(c.analysis).citizen_explanation

    def save_review(self, cid, department, urgency, status, note, reply, request: gr.Request):
        """المخرجات: رسالة، الملاحظة، الرد."""
        reply = (reply or "").strip()[:1000]
        try:
            if not cid:
                raise ValueError(PICK_FIRST)
            if not (department and urgency and status):
                raise ValueError("اختر القسم والاستعجال والحالة قبل الحفظ.")
            c = self.desk.store.get(cid)
            if reply and c and not c.citizen_id:
                raise ValueError("هذا البلاغ غير مرتبط بحساب مواطن، فلا يصل الرد لأحد. امسح الرد ثم احفظ.")
            self.desk.store.employee_update(cid, department=department, urgency=urgency, status=status, note=(note or "").strip()[:300],
                                            reply=reply, by=self.me(request).name)
        except Exception as exc:  # noqa: BLE001
            return self._fail(exc), gr.skip(), gr.skip()
        return self._done(f"حُفظت مراجعة البلاغ {cid}", "وصل ردك إلى المواطن." if reply else ""), "", ""

    def reanalyze(self, cid, request: gr.Request):
        if not cid:
            yield self.ui.error(ValueError(PICK_FIRST))
            return
        yield self.ui.loading("يعيد Gemini تحليل البلاغ…")
        try:
            self.desk.reanalyze(cid, by=self.me(request).name)
            yield self._done(f"أُعيد تحليل البلاغ {cid}")
        except Exception as exc:  # noqa: BLE001
            yield self._fail(exc)

    def compare(self, cid, image_path, request: gr.Request):
        try:
            if not cid:
                raise ValueError(PICK_FIRST)
            if not image_path:
                raise ValueError("ارفع صورة المتابعة أولًا.")
            after, by = load_image(image_path), self.me(request).name
        except Exception as exc:  # noqa: BLE001
            yield self._fail(exc), gr.skip()
            return
        yield self.ui.loading("يقارن Gemini الصورتين…"), gr.skip()
        try:
            self.desk.compare_repair(cid, after, by=by)
            yield self._done("اكتملت المقارنة", "النتيجة في تفاصيل البلاغ أدناه. الصور وحدها لا تؤكد الإصلاح."), None
        except Exception as exc:  # noqa: BLE001
            yield self._fail(exc), gr.skip()

    def _review_link(self, value, verdict: str, request: gr.Request) -> str:
        try:
            if not value:
                raise ValueError("اختر زوجًا من القائمة أولًا.")
            a, b, kind = value.split("|")
            self.desk.store.review_link(a, b, kind, verdict, by=self.me(request).name)
        except Exception as exc:  # noqa: BLE001
            return self._fail(exc)
        return self._done("أُكد الارتباط" if verdict == "confirmed" else "استُبعد الاقتراح", "البلاغان الأصليان محفوظان دون تغيير.")

    def confirm_link(self, value, request: gr.Request):
        return self._review_link(value, "confirmed", request)

    def dismiss_link(self, value, request: gr.Request):
        return self._review_link(value, "dismissed", request)

    def ask_link(self, value):
        if not value:
            yield self.ui.error(ValueError("اختر زوجًا من القائمة أولًا."))
            return
        yield self.ui.loading("يقارن Gemini البلاغين…")
        try:
            a, b, _ = value.split("|")
            yield self.ui.link_assessment(self.desk.assess_link(a, b).data)
        except Exception as exc:  # noqa: BLE001
            yield self._fail(exc)

    def import_sample(self, n, progress=gr.Progress()):
        try:
            r = self.desk.import_sample(int(n), lambda i, total: progress((i, total), desc=self.t("تحليل البلاغات")))
        except Exception as exc:  # noqa: BLE001
            return self._fail(exc)
        done = self._done(f"أُضيف {r.added} بلاغ", f"منها {r.from_cache} من الذاكرة المؤقتة دون طلب جديد. بقي {r.remaining} في الملف.", "go" if r.added else "warn")
        return done + (self.ui.error(r.error) if r.error else "")

    def delete_sample(self):
        try:
            removed = self.desk.store.delete_dataset_sample()
        except Exception as exc:  # noqa: BLE001
            return self._fail(exc)
        return self._done(f"أُزيل {removed} بلاغ من العينة", "بلاغات المواطنين وملفات البيانات لم تتغير.")

    # ------------------------------------------------------------------ التقييم
    def evaluation(self):
        """المخرجات: النتائج، المقارنة مع النموذج الأساسي."""
        r = load_results(OUT_DIR)
        parts = []
        if r["test"]:
            parts.append(self.ui.evaluation_split(r["test"], "نتيجة الاختبار", "ملف dev كاملًا، ولم يُستخدم في اختيار العتبة."))
        if r["validation"]:
            parts.append(self.ui.evaluation_split(r["validation"], "نتيجة التحقق", "عينة من ملف التدريب، ومنها اختيرت العتبة."))
        try:
            base = json.loads((REPORTS_DIR / "metrics.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            base = None
        return self.ui.wrap(*parts) if parts else self.ui.evaluation_missing(), self.ui.baseline_view(base, r["test"])

    def lab(self, missed, wrong, false_up, review, threshold):
        pred = load_results(OUT_DIR)["validation_predictions"]
        if pred is None:
            return self._done("تجربة العتبة تحتاج نتائج التحقق", "شغّل التقييم أولًا، ثم اضغط «حدّث النتائج».", "warn")
        try:
            costs = CostMatrix(missed_urgent=missed, wrong_department=wrong, false_escalation=false_up, human_review=review)
        except ValueError:
            return self.ui.error(ValueError("أدخل أوزانًا بين 0 و1000."))
        table = threshold_table(pred, costs)
        return self.ui.threshold_lab(table, float(threshold), choose_threshold(table))

    # ------------------------------------------------------------------ المدير: الحسابات
    def admin_tabs(self, request: gr.Request):
        """المخرجات: تبويب الحسابات، تبويب إعدادات النظام. الإخفاء للترتيب فقط، وكل دالة للمدير تتحقق بنفسها."""
        try:
            admin = self.me(request).role == "admin"
        except (AccountError, StorageError):
            admin = False
        return gr.Tab(visible=admin), gr.Tab(visible=admin)

    def accounts_view(self, selected, request: gr.Request):
        """المخرجات: الجدول، قائمة الحسابات."""
        try:
            self.desk.accounts.require_admin(request.username)
            users = self.desk.store.users()
        except Exception as exc:  # noqa: BLE001
            return self._fail(exc), gr.skip()
        choices = [(f"{u.name} ({self.t(ROLE_AR[u.role])}, {u.email})", u.id) for u in sorted(users, key=lambda u: not u.is_staff)]
        return self.ui.accounts_table(users), gr.Dropdown(choices=choices, value=selected if selected in {u.id for u in users} else None)

    def add_staff(self, name, email, role, request: gr.Request):
        """المخرجات: رسالة فيها كلمة المرور المؤقتة، ثم الاسم والبريد."""
        try:
            user, password = self.desk.accounts.add_staff(request.username, name=name, email=email, role=role)
        except Exception as exc:  # noqa: BLE001
            return self._fail(exc), gr.skip(), gr.skip()
        return self.ui.new_password(user.name, password), "", ""

    def _account(self, uid, request: gr.Request, change) -> str:
        """`change` تنفذ التغيير وتعيد الرسالة."""
        try:
            self.desk.accounts.require_admin(request.username)
            user = self.desk.store.user(uid) if uid else None
            if user is None:
                raise AccountError("اختر حسابًا من القائمة أولًا.")
            return change(user)
        except Exception as exc:  # noqa: BLE001
            return self._fail(exc)

    def reset_password(self, uid, request: gr.Request):
        return self._account(uid, request, lambda u: self.ui.new_password(u.name, self.desk.accounts.reset_password(request.username, u.id)))

    def toggle_active(self, uid, request: gr.Request):
        def change(u):
            now = self.desk.accounts.set_active(request.username, u.id, not u.active).active
            return self._done("الحساب مفعّل الآن" if now else "أُوقف الحساب", "" if now else "خرج صاحبه من كل أجهزته. بلاغاته وسجله لم يتغيرا.")
        return self._account(uid, request, change)

    def toggle_role(self, uid, request: gr.Request):
        def change(u):
            now = self.desk.accounts.set_role(request.username, u.id, "employee" if u.role == "admin" else "admin").role
            return self._done("صار الحساب مديرًا" if now == "admin" else "صار الحساب موظفًا")
        return self._account(uid, request, change)

    # ------------------------------------------------------------------ المدير: إعدادات النظام
    def status(self, request: gr.Request) -> str:
        try:
            self.desk.accounts.require_admin(request.username)
            return self._status()
        except Exception as exc:  # noqa: BLE001
            return self._fail(exc)

    def _status(self) -> str:
        t = self.desk.threshold
        return self.ui.settings_status(has_key=self.desk.config.has_key, model=self.desk.model, usage=self.desk.service.client.cache.usage_today(),
                                       limit=self.desk.config.daily_request_limit, rpm=self.desk.config.requests_per_minute,
                                       threshold=t.value, threshold_source=t.label_ar, saved_ar=self.desk.store.place_ar) + (
            self.ui.wrap(self.ui.notice("هذه الإعدادات مؤقتة على الاستضافة", "تعود إلى قيمها الأصلية عند إعادة تشغيل الخادم.", "warn")) if is_public() else "")

    def test_connection(self, request: gr.Request):
        yield self.ui.loading("يرسل طلبًا صغيرًا إلى Gemini…")
        try:
            self.desk.accounts.require_admin(request.username)
            r = self.desk.service.ping()
            yield self._done("الاتصال يعمل", f"رد النموذج {r.model} خلال {r.latency_ms / 1000:.1f} ثانية.")
        except Exception as exc:  # noqa: BLE001
            yield self._fail(exc)

    def save_settings(self, model, manual, threshold, review_oos, language, missed, wrong, false_up, review, request: gr.Request):
        """المخرجات: رسالة، الحالة."""
        try:
            self.desk.accounts.require_admin(request.username)
            model = (model or "").strip()
            if not model.startswith("gemini-"):
                raise ValueError("اسم النموذج يبدأ بـ gemini- كما يظهر في Google AI Studio.")
            self.desk.update_settings(RuntimeSettings(
                model=None if model == self.desk.config.model else model, confidence_threshold=float(threshold) if manual else None,
                review_out_of_scope=bool(review_oos), language=language,
                costs=CostMatrix(missed_urgent=missed, wrong_department=wrong, false_escalation=false_up, human_review=review)))
        except Exception as exc:  # noqa: BLE001
            return self._fail(exc), gr.skip()
        return self._done("حُفظت الإعدادات", "تُطبق على البلاغات الجديدة. القرارات السابقة لا تتغير."), self._status()


def build_staff(desk: ComplaintDesk, lang: str = "ar") -> gr.Blocks:
    h = StaffHandlers(desk, lang)
    t, s = h.t, desk.settings
    districts = [(t("غير محدد"), ""), *((t(d), d) for d in desk.districts)]
    departments = [(t(d), d) for d in DEPARTMENTS]
    urgencies = [(t(v), k) for k, v in URGENCY_AR.items()]
    statuses = [(t(v), k) for k, v in STATUS_AR.items()]
    everything = (t("الكل"), ANY)
    weights = {"minimum": 0, "maximum": 1000}

    with gr.Blocks(title=t("بلاغات المدينة"), analytics_enabled=False) as demo:
        top = portal_header(h, demo)
        with gr.Tabs():
            # ------------------------------------------------------- لوحة الموظف
            with gr.Tab(t("لوحة الموظف")) as tab_board:
                with gr.Tabs():
                    with gr.Tab(t("نظرة عامة")):
                        refresh = gr.Button(t("حدّث اللوحة"))
                        summary = gr.HTML()
                        with gr.Row():
                            f_search = gr.Textbox(label=t("بحث"), placeholder=t("كلمة أو حي أو رقم بلاغ"))
                            f_department = gr.Dropdown([everything, *departments], value=ANY, label=t("القسم"))
                            f_urgency = gr.Dropdown([everything, *urgencies], value=ANY, label=t("الاستعجال"))
                            f_status = gr.Dropdown([everything, *statuses], value=ANY, label=t("الحالة"))
                        table = gr.HTML()
                    with gr.Tab(t("مراجعة بلاغ")):
                        pick = gr.Dropdown([], label=t("البلاغ"), value=None, info=t("الأول في القائمة هو الأولى بالمراجعة"))
                        with gr.Row():
                            with gr.Column(scale=3, min_width=320):
                                with gr.Row():
                                    e_department = gr.Dropdown(departments, label=t("القسم بعد المراجعة"), value=None)
                                    e_urgency = gr.Dropdown(urgencies, label=t("الاستعجال"), value=None)
                                    e_status = gr.Dropdown(statuses, label=t("الحالة"), value=None)
                                e_reply = gr.Textbox(label=t("رد على المواطن"), lines=3, max_length=1000, info=t("يصل إلى المواطن في «بلاغاتي» مع تنبيه"))
                                e_suggest = gr.Button(t("اقترح ردًا"), size="sm")
                                e_note = gr.Textbox(label=t("ملاحظة داخلية"), max_length=300, info=t("يراها الموظفون فقط"))
                                with gr.Row():
                                    e_save = gr.Button(t("احفظ المراجعة"), variant="primary")
                                    e_again = gr.Button(t("أعد التحليل"))
                            with gr.Column(scale=2, min_width=280):
                                after = gr.Image(label=t("صورة بعد الإصلاح"), type="filepath", sources=["upload", "clipboard"], height=200, buttons=[])
                                compare = gr.Button(t("قارن مع صورة البلاغ"))
                        review_msg = gr.HTML()
                        detail = gr.HTML()
                    with gr.Tab(t("المكرر والمترابط")):
                        links = gr.HTML()
                        link_pick = gr.Dropdown([], label=t("الزوج"), value=None)
                        with gr.Row():
                            l_ok = gr.Button(t("أكد الارتباط"), variant="primary")
                            l_no = gr.Button(t("استبعد الاقتراح"))
                            l_ask = gr.Button(t("اسأل Gemini عن الارتباط"))
                        link_msg = gr.HTML()
                    with gr.Tab(t("عينة للعرض")):
                        gr.HTML(h._done("بلاغات حقيقية من ملف dev", "يحللها Gemini فعلًا وتظهر موسومة «عينة من بيانات المشروع». "
                                        "كل بلاغ يستهلك طلبًا، إلا ما حُلل سابقًا في التقييم.", "info"))
                        s_n = gr.Slider(5, 60, value=20, step=5, label=t("عدد البلاغات"))
                        with gr.Row():
                            s_add = gr.Button(t("حلّل وأضف العينة"), variant="primary")
                            s_del = gr.Button(t("أزل العينة"))
                        sample_msg = gr.HTML()

            # ------------------------------------------------------- مركز التحليل
            with gr.Tab(t("مركز التحليل")):
                with gr.Row():
                    with gr.Column(scale=3, min_width=320):
                        an_text = gr.Textbox(label=t("نص البلاغ"), lines=4, max_length=MAX_TEXT_CHARS, info=t("تحليل دون حفظ أو إرسال"))
                        an_district = gr.Dropdown(districts, label=t("الحي"), value="", allow_custom_value=True)
                        an_btn = gr.Button(t("حلّل البلاغ"), variant="primary")
                        gr.Examples([[x] for x in ANALYSIS_EXAMPLES], inputs=[an_text], label=t("أمثلة من بيانات التدريب"))
                    with gr.Column(scale=2, min_width=280):
                        an_image = gr.Image(label=t("صورة (اختيارية)"), type="filepath", sources=["upload", "clipboard"], height=260, buttons=[])
                analysis = gr.HTML(h.ui.analysis_empty())

            # ------------------------------------------------------- التقييم
            with gr.Tab(t("التحليلات والتقييم")) as tab_eval:
                ev_refresh = gr.Button(t("حدّث النتائج"))
                ev_main = gr.HTML()
                ev_base = gr.HTML()
                gr.HTML(h.ui.wrap(h.ui.sheet("تجربة العتبة والتكلفة", "<div>غيّر الأوزان أو العتبة لترى الأثر على بيانات التحقق. لا تُرسل أي طلبات إلى Gemini هنا.</div>")))
                with gr.Row():
                    c1 = gr.Number(s.costs.missed_urgent, label=t("عاجل عولج آليًا"), **weights)
                    c2 = gr.Number(s.costs.wrong_department, label=t("قسم خاطئ آليًا"), **weights)
                    c3 = gr.Number(s.costs.false_escalation, label=t("تصعيد غير لازم"), **weights)
                    c4 = gr.Number(s.costs.human_review, label=t("مراجعة موظف"), **weights)
                lab_t = gr.Slider(0.5, 1.0, value=max(0.5, desk.threshold.value), step=0.01, label=t("عتبة إشارة الثقة"))
                lab = gr.HTML()

            # ------------------------------------------------------- الحسابات (المدير)
            with gr.Tab(t("الحسابات"), visible=False) as tab_accounts:
                with gr.Row():
                    with gr.Column(min_width=300):
                        with gr.Group():
                            n_name = gr.Textbox(label=t("اسم الموظف"), max_length=80)
                            n_email = gr.Textbox(label=t("البريد الإلكتروني"), type="email", max_length=254)
                            n_role = gr.Radio([(t("موظف"), "employee"), (t("مدير"), "admin")], value="employee", label=t("نوع الحساب"),
                                              info=t("المدير يضيف الحسابات ويغيّر إعدادات النظام"))
                            n_add = gr.Button(t("أضف الحساب"), variant="primary")
                    with gr.Column(min_width=300):
                        a_pick = gr.Dropdown([], label=t("حساب موجود"), value=None)
                        a_reset = gr.Button(t("كلمة مرور مؤقتة جديدة"))
                        a_active = gr.Button(t("أوقف الحساب أو فعّله"))
                        a_role = gr.Button(t("بدّل بين موظف ومدير"))
                a_msg = gr.HTML()
                a_table = gr.HTML()

            # ------------------------------------------------------- إعدادات النظام (المدير)
            with gr.Tab(t("إعدادات النظام"), visible=False) as tab_system:
                with gr.Row():
                    with gr.Column(scale=2, min_width=320):
                        status = gr.HTML()
                        ping = gr.Button(t("اختبر الاتصال"))
                        ping_msg = gr.HTML()
                    with gr.Column(scale=3, min_width=320):
                        st_model = gr.Dropdown(sorted({*SUGGESTED_MODELS, desk.config.model, desk.model}), value=desk.model, allow_custom_value=True,
                                               label=t("نموذج Gemini"), info=t("تغيير النموذج يستلزم إعادة التقييم لاختيار عتبته"))
                        st_lang = gr.Radio([(t("لغة المواطن"), "auto"), (t("العربية دائمًا"), "ar"), (t("الإنجليزية دائمًا"), "en")], value=s.language, label=t("لغة ردود Gemini"))
                        st_manual = gr.Checkbox(s.confidence_threshold is not None, label=t("حدد العتبة يدويًا بدل المختارة من التحقق"))
                        st_threshold = gr.Slider(0, 1, value=desk.threshold.value, step=0.01, label=t("عتبة إشارة الثقة"))
                        st_oos = gr.Checkbox(s.review_out_of_scope, label=t("بلاغات خارج الاختصاص يراجعها موظف"))
                        with gr.Row():
                            k1 = gr.Number(s.costs.missed_urgent, label=t("وزن: عاجل عولج آليًا"), **weights)
                            k2 = gr.Number(s.costs.wrong_department, label=t("وزن: قسم خاطئ"), **weights)
                        with gr.Row():
                            k3 = gr.Number(s.costs.false_escalation, label=t("وزن: تصعيد غير لازم"), **weights)
                            k4 = gr.Number(s.costs.human_review, label=t("وزن: مراجعة موظف"), **weights)
                        st_save = gr.Button(t("احفظ الإعدادات"), variant="primary")
                        st_msg = gr.HTML()

            with gr.Tab(t("إعداداتي")):
                settings_tab(h, demo, top)

        # ----------------------------------------------------------- الربط
        board_in = [f_search, f_department, f_urgency, f_status, pick, link_pick]
        board_out = [summary, table, pick, links, link_pick]
        detail_out = [detail, e_department, e_urgency, e_status]
        an_btn.click(h.analyze, [an_text, an_district, an_image], [analysis])

        refresh.click(h.board, board_in, board_out)
        tab_board.select(h.board, board_in, board_out)
        f_search.submit(h.board, board_in, board_out)
        for box in (f_department, f_urgency, f_status):
            box.input(h.board, board_in, board_out)
        pick.change(h.complaint, [pick], detail_out)
        pick.input(h.clear_drafts, None, [review_msg, e_note, e_reply, after], show_progress="hidden")
        e_suggest.click(h.suggest_reply, [pick], [e_reply])
        e_save.click(h.save_review, [pick, e_department, e_urgency, e_status, e_note, e_reply], [review_msg, e_note, e_reply]) \
            .then(h.complaint, [pick], detail_out).then(h.board, board_in, board_out)
        e_again.click(h.reanalyze, [pick], [review_msg]).then(h.complaint, [pick], detail_out).then(h.board, board_in, board_out)
        compare.click(h.compare, [pick, after], [review_msg, after]).then(h.complaint, [pick], detail_out)
        l_ok.click(h.confirm_link, [link_pick], [link_msg]).then(h.board, board_in, board_out)
        l_no.click(h.dismiss_link, [link_pick], [link_msg]).then(h.board, board_in, board_out)
        l_ask.click(h.ask_link, [link_pick], [link_msg])
        s_add.click(h.import_sample, [s_n], [sample_msg]).then(h.board, board_in, board_out)
        s_del.click(h.delete_sample, None, [sample_msg]).then(h.board, board_in, board_out)

        lab_in = [c1, c2, c3, c4, lab_t]
        for trigger in (ev_refresh.click, tab_eval.select):
            trigger(h.evaluation, None, [ev_main, ev_base]).then(h.lab, lab_in, [lab])
        for box in (c1, c2, c3, c4):
            box.change(h.lab, lab_in, [lab])
        lab_t.release(h.lab, lab_in, [lab])

        listing = (h.accounts_view, [a_pick], [a_table, a_pick])
        tab_accounts.select(*listing)
        n_add.click(h.add_staff, [n_name, n_email, n_role], [a_msg, n_name, n_email]).then(*listing)
        for button, action in ((a_reset, h.reset_password), (a_active, h.toggle_active), (a_role, h.toggle_role)):
            button.click(action, [a_pick], [a_msg]).then(*listing)

        ping.click(h.test_connection, None, [ping_msg]).then(h.status, None, [status])
        tab_system.select(h.status, None, [status])
        st_save.click(h.save_settings, [st_model, st_manual, st_threshold, st_oos, st_lang, k1, k2, k3, k4], [st_msg, status])
        demo.load(h.admin_tabs, None, [tab_accounts, tab_system], show_progress="hidden")
        demo.load(h.board, board_in, board_out)
    return demo
