"""بوابة المواطن: بلاغ جديد، وبلاغاتي، والإعدادات.

لا يظهر هنا أي تصنيف أو تحليل أو اسم خدمة. يصل ذلك كله إلى الموظف فقط.
"""
from __future__ import annotations

import os

os.environ.setdefault("GRADIO_ANALYTICS_ENABLED", "False")

import gradio as gr  # noqa: E402

from ..accounts import CITIZEN, AccountError, Preferences  # noqa: E402
from ..ai.client import Turn  # noqa: E402
from ..ai.errors import GeminiError  # noqa: E402
from ..ai.schemas import ChatTurnResult  # noqa: E402
from ..ai.service import MAX_TEXT_CHARS  # noqa: E402
from ..store import StorageError  # noqa: E402
from ..text import normalize_arabic  # noqa: E402
from ..workflow import ComplaintDesk  # noqa: E402
from .common import PortalHandlers, load_image, log, portal_header, settings_tab  # noqa: E402

GREETING = "أهلًا بك. وش المشكلة اللي تبي تبلغ عنها؟ اكتبها بكلامك العادي، وتقدر ترفق صورة."
# أمثلة من ملف التدريب فقط
CHAT_EXAMPLES = {"ar": ["فيه مشكلة عندنا بالشارع", "حفرة بنص الطريق والسيارات تنزل فيها"], "en": ["There is a water leak near my house"]}
MAX_ADDRESS = 300


class CitizenHandlers(PortalHandlers):
    """كل دالة هنا تعيد عدد قيم يساوي عدد المخرجات المربوطة بها في build_citizen."""

    portal = CITIZEN

    def new_chat(self) -> dict:
        return {"display": [{"role": "assistant", "content": self.t(GREETING)}], "turns": [], "image": None, "draft": None, "pending": None,
                "filled": {"district": "", "address": ""}}

    @staticmethod
    def _log(exc: Exception) -> None:
        """المواطن يرى رسالة بسيطة، والسبب التقني يبقى في نافذة التشغيل."""
        if isinstance(exc, (GeminiError, StorageError)):
            log.warning("citizen request failed: %s (%s)", exc.title_ar, type(exc).__name__)
        elif not isinstance(exc, ValueError):
            log.exception("citizen request failed")

    def _sorry(self, exc: Exception) -> str:
        self._log(exc)
        return self.ui.citizen_error(exc)

    # ------------------------------------------------------------------ المحادثة
    def chat_add(self, message, state):
        """يعرض رسالة المواطن فورًا، ثم تطلب chat_reply رد المساعد."""
        state = state or self.new_chat()
        message = message if isinstance(message, dict) else {"text": message or "", "files": []}
        text = (message.get("text") or "").strip()[:MAX_TEXT_CHARS]
        files = [f if isinstance(f, str) else f.get("path") for f in (message.get("files") or [])]
        state["pending"] = None
        if not text and not files:
            return gr.MultimodalTextbox(value=None, interactive=True), state["display"], state
        try:
            image = load_image(files[0]) if files else None
        except ValueError as exc:
            display = state["display"] + [{"role": "assistant", "content": self.t(str(exc))}]
            return gr.MultimodalTextbox(value={"text": text, "files": []}, interactive=True), display, state
        state["pending"] = {"text": text, "file": files[0] if files else None, "image": image}
        return gr.MultimodalTextbox(value=None, interactive=False), self._shown(state), state

    @staticmethod
    def _shown(state: dict) -> list[dict]:
        shown, pending = list(state["display"]), state["pending"]
        if pending["file"]:
            shown.append({"role": "user", "content": {"path": pending["file"]}})
        if pending["text"]:
            shown.append({"role": "user", "content": pending["text"]})
        return shown

    def _count(self, kind: str, uid: str) -> None:
        limit = getattr(self.desk.accounts, kind)
        if limit.blocked(uid):
            raise AccountError("أرسلت كثيرًا خلال وقت قصير. حاول بعد ساعة.")
        limit.hit(uid)

    def chat_reply(self, state, district, address, request: gr.Request):
        """المخرجات: خانة الكتابة، المحادثة، الحالة، ما وصلنا، الحي، العنوان."""
        state = state or self.new_chat()
        pending = state["pending"]
        if pending is None:
            return (gr.MultimodalTextbox(interactive=True), gr.skip(), state, gr.skip(), gr.skip(), gr.skip())
        shown, image = self._shown(state), pending["image"]
        # تُرسل أحدث صورة فقط مع المحادثة، حتى لا يتكرر إرسال الصور القديمة في كل رسالة
        past = [Turn(x.role, x.text or "(صورة سابقة)") for x in state["turns"]] if image else list(state["turns"])
        turns = past + [Turn("user", pending["text"] or "أرفقت صورة للمشكلة.", (image,) if image else ())]
        state["pending"] = None
        try:
            self._count("messages", self.me(request).id)
            r = self.desk.chat(turns).data
        except Exception as exc:  # noqa: BLE001
            self._log(exc)
            why = str(exc) if isinstance(exc, AccountError) else "المساعد غير متاح الآن. رسالتك باقية في خانة الكتابة، وتقدر ترسل بلاغك من «نموذج»."
            note = {"role": "assistant", "content": self.t(why)}
            back = {"text": pending["text"], "files": [pending["file"]] if pending["file"] else []}
            return (gr.MultimodalTextbox(value=back, interactive=True), state["display"] + [note], state, gr.skip(), gr.skip(), gr.skip())
        state["display"] = shown + [{"role": "assistant", "content": r.reply}]
        state["turns"] = turns + [Turn("model", r.reply)]
        state["image"] = image or state["image"]
        state["draft"] = r.model_dump()
        # ما كتبه المواطن بنفسه في خانتي المكان لا يستبدله المساعد
        found = {"district": self._district(r.district) if r.district else "", "address": r.location_text}
        fill = {k: v for k, v in found.items() if v and (now := {"district": district, "address": address}[k] or "") in ("", state["filled"][k]) and v != now}
        state["filled"] = state["filled"] | fill
        place = any((district, address, *fill.values()))
        return (gr.MultimodalTextbox(value=None, interactive=True), state["display"], state,
                self.ui.progress_panel(r, has_image=state["image"] is not None, has_place=place), fill.get("district", gr.skip()), fill.get("address", gr.skip()))

    def _district(self, name: str) -> str:
        """يطابق اسم الحي مع القائمة المعروفة رغم اختلاف الإملاء، أو يبقيه كما قاله المواطن."""
        key = normalize_arabic(name).removeprefix("حي ").strip()
        return next((d for d in self.desk.districts if normalize_arabic(d) == key), name)

    def chat_reset(self):
        state = self.new_chat()
        return gr.MultimodalTextbox(value=None, interactive=True), state["display"], state, self.ui.progress_panel(None), "", "", ""

    def chat_submit(self, state, district, address, request: gr.Request):
        """المخرجات: الإيصال، الحالة، المحادثة، ما وصلنا، الحي، العنوان.

        يُفرَّغ المكان بعد الحفظ حتى لا ينتقل إلى البلاغ التالي في المحادثة نفسها.
        """
        keep = (gr.skip(),) * 5
        draft = ChatTurnResult.model_validate(state["draft"]) if state and state.get("draft") else None
        if draft is None or not (draft.complaint_text or state["image"]):
            yield (self.ui.citizen_error(ValueError("اشرح المشكلة للمساعد أولًا، أو استخدم «نموذج».")), *keep)
            return
        yield (self.ui.loading("نرسل بلاغك…"), *keep)
        try:
            me = self.me(request).id
            self._count("reports", me)
            words = "\n".join(x.text for x in state["turns"] if x.role == "user")
            c = self.desk.submit(draft.complaint_text, source="chat", district=(district or "")[:80], location=(address or draft.location_text)[:MAX_ADDRESS],
                                 image=state["image"], citizen_words=words, citizen_id=me).complaint
        except Exception as exc:  # noqa: BLE001
            yield (self._sorry(exc), *keep)
            return
        fresh = self.new_chat()
        fresh["display"] = state["display"] + [{"role": "assistant", "content": self.t(f"تم استلام بلاغك برقم {c.id}. إذا عندك بلاغ ثاني، اكتبه هنا.")}]
        yield (self.ui.receipt(c), fresh, fresh["display"], self.ui.progress_panel(None), "", "")

    # ------------------------------------------------------------------ النموذج
    def form_submit(self, text, district, address, image_path, request: gr.Request):
        """المخرجات: الإيصال، ثم النص والحي والعنوان والصورة.

        تُفرَّغ الحقول بعد الحفظ فقط حتى لا تسجل ضغطة ثانية بلاغًا مكررًا، وتبقى كما هي عند الخطأ.
        """
        keep = (gr.skip(),) * 4
        yield self.ui.loading("نرسل بلاغك…"), *keep
        try:
            me = self.me(request).id
            self._count("reports", me)
            c = self.desk.submit((text or "")[:MAX_TEXT_CHARS], source="form", district=(district or "")[:80], location=(address or "")[:MAX_ADDRESS],
                                 image=load_image(image_path), citizen_id=me).complaint
        except Exception as exc:  # noqa: BLE001
            yield self._sorry(exc), *keep
            return
        yield self.ui.receipt(c), "", "", "", None

    # ------------------------------------------------------------------ العنوان المحفوظ وبلاغاتي
    def use_saved_address(self, request: gr.Request):
        try:
            p = Preferences.of(self.me(request))
        except Exception as exc:  # noqa: BLE001
            raise self._stop(exc) from None
        if not (p.address or p.district):
            gr.Info(self.t("ما عندك عنوان محفوظ. أضفه من «الإعدادات»."))
            return gr.skip(), gr.skip()
        return p.district, p.address

    def save_address(self, district, address, request: gr.Request):
        self._save(request, district=(district or "").strip()[:80], address=(address or "").strip()[:MAX_ADDRESS])
        gr.Info(self.t("حُفظ العنوان"))

    def my_cases(self, request: gr.Request) -> str:
        try:
            return self.ui.citizen_cases(self.desk.store.for_citizen(self.me(request).id))
        except AccountError as exc:
            return self.ui.citizen_error(exc)
        except Exception as exc:  # noqa: BLE001
            self._log(exc)
            return self.ui.wrap(self.ui.notice("تعذّر عرض بلاغاتك الآن", "بلاغاتك محفوظة. حاول بعد قليل.", "stop"))


def build_citizen(desk: ComplaintDesk, lang: str = "ar") -> gr.Blocks:
    h = CitizenHandlers(desk, lang)
    t = h.t
    districts = [(t("غير محدد"), ""), *((t(d), d) for d in desk.districts)]

    def place() -> tuple[gr.Dropdown, gr.Textbox]:
        district = gr.Dropdown(districts, label=t("الحي"), value="", allow_custom_value=True)
        address = gr.Textbox(label=t("العنوان"), lines=2, max_length=MAX_ADDRESS, placeholder=t("الشارع، رقم المبنى، أقرب معلم"))
        gr.Button(t("استخدم عنواني المحفوظ"), size="sm").click(h.use_saved_address, None, [district, address], show_progress="hidden")
        return district, address

    with gr.Blocks(title=t("بلاغات المدينة"), analytics_enabled=False) as demo:
        top = portal_header(h, demo)
        with gr.Tabs():
            with gr.Tab(t("بلاغ جديد")):
                with gr.Tabs():
                    with gr.Tab(t("محادثة")):
                        state = gr.State(h.new_chat())
                        with gr.Row():
                            with gr.Column(scale=3, min_width=320):
                                chatbot = gr.Chatbot(value=h.new_chat()["display"], label=t("المساعد"), height=440, rtl=lang == "ar", allow_tags=False, buttons=[])
                                chat_in = gr.MultimodalTextbox(placeholder=t("اكتب المشكلة أو أرفق صورة…"), show_label=False, rtl=lang == "ar", lines=1,
                                                               file_types=["image"], file_count="single", sources=["upload"])
                                gr.Examples([[{"text": x, "files": []}] for x in CHAT_EXAMPLES[lang]], inputs=[chat_in], label=t("أمثلة"))
                            with gr.Column(scale=2, min_width=300):
                                checks = gr.HTML(h.ui.progress_panel(None))
                                c_district, c_address = place()
                                send = gr.Button(t("أرسل البلاغ"), variant="primary")
                                restart = gr.Button(t("محادثة جديدة"))
                                chat_receipt = gr.HTML()
                    with gr.Tab(t("نموذج")):
                        with gr.Row():
                            with gr.Column(scale=3, min_width=320):
                                f_text = gr.Textbox(label=t("وصف المشكلة"), lines=5, max_length=MAX_TEXT_CHARS, placeholder=t("وش المشكلة، ومن متى، وهل فيها خطر؟"))
                                f_district, f_address = place()
                                f_send = gr.Button(t("أرسل البلاغ"), variant="primary")
                            with gr.Column(scale=2, min_width=300):
                                f_image = gr.Image(label=t("صورة المشكلة (اختيارية)"), type="filepath", sources=["upload", "clipboard"], height=260, buttons=[])
                                f_receipt = gr.HTML()
            with gr.Tab(t("بلاغاتي")) as tab_cases:
                cases = gr.HTML()
            with gr.Tab(t("الإعدادات")):
                settings_tab(h, demo, top, districts)

        chat_in.submit(h.chat_add, [chat_in, state], [chat_in, chatbot, state], show_progress="hidden") \
            .then(h.chat_reply, [state, c_district, c_address], [chat_in, chatbot, state, checks, c_district, c_address])
        for trigger in (restart.click, chatbot.clear):
            trigger(h.chat_reset, None, [chat_in, chatbot, state, checks, c_district, c_address, chat_receipt])
        send.click(h.chat_submit, [state, c_district, c_address], [chat_receipt, state, chatbot, checks, c_district, c_address])
        form = [f_text, f_district, f_address, f_image]
        f_send.click(h.form_submit, form, [f_receipt, *form])
        tab_cases.select(h.my_cases, None, [cases])
    return demo
