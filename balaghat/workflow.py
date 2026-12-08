"""مسار البلاغ الكامل: Gemini ← محرك القرار ← درجة الاكتمال ← الحفظ ← البحث عن المكرر.

هذه هي الطبقة الوحيدة التي تستدعيها الواجهة.
"""
from __future__ import annotations

import logging
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from .accounts import Accounts
from .ai.cache import ResponseCache
from .ai.client import GeminiClient, GeminiResult, Turn
from .ai.errors import GeminiError
from .ai.images import PreparedImage, prepare_image
from .ai.schemas import ChatTurnResult, LinkAssessment, RepairComparison
from .ai.service import AnalysisResult, GeminiService
from .data import load_labeled
from .engine import Decision, EnginePolicy, decide, failed_analysis_decision
from .quality import QualityScore, score_complaint
from .settings import (GeminiConfig, ResolvedThreshold, RuntimeSettings, SettingsStore, SupabaseConfig, resolve_threshold, storage_dir)
from .similarity import Item, Link, find_links
from .store import Complaint, ComplaintStore, LocalImages, StorageError

log = logging.getLogger("balaghat.workflow")


@dataclass(frozen=True)
class AnalysisBundle:
    """كل ما تعرضه صفحة التحليل عن بلاغ واحد."""

    result: AnalysisResult
    decision: Decision
    quality: QualityScore
    text: str = ""


@dataclass(frozen=True)
class Submission:
    complaint: Complaint
    links: list[Link] = field(default_factory=list)
    error: GeminiError | None = None


@dataclass(frozen=True)
class SampleImport:
    added: int
    from_cache: int
    remaining: int
    error: GeminiError | None = None


class ComplaintDesk:
    def __init__(self, *, config: GeminiConfig | None = None, storage: Path | None = None,
                 service: GeminiService | None = None, policy_path: Path | None = None,
                 store: ComplaintStore | None = None, images=None):
        self.storage = Path(storage) if storage else storage_dir()
        self.storage.mkdir(parents=True, exist_ok=True)
        self.config = config or GeminiConfig.from_env()
        self.settings_store = SettingsStore(self.storage / "settings.json")
        self.settings = self.settings_store.load()
        self.store = store or ComplaintStore(self.storage / "complaints.db")
        self.accounts = Accounts(self.store)
        self.images = images or LocalImages(self.storage / "uploads")
        self.service = service or GeminiService(GeminiClient(self.config, ResponseCache(self.storage / "gemini_cache.db")))
        self._policy_path = policy_path
        self.service.client.set_model(self.model)

    @classmethod
    def from_env(cls) -> "ComplaintDesk":
        """مكتب البلاغات كما يحدده .env: الحفظ في Supabase إن كُتبت بياناته، وإلا على هذا الجهاز.

        الاختبارات وأوامر التقييم تستخدم ComplaintDesk() مباشرة، فلا تلمس Supabase أبدًا.
        """
        config = SupabaseConfig.from_env()
        if config is None:
            return cls()
        try:
            from .cloud import connect
        except ModuleNotFoundError as exc:
            raise StorageError(f"مكتبة {exc.name} غير مثبتة", "نفّذ: python -m pip install -r requirements.txt") from exc
        store, images = connect(config)
        return cls(store=store, images=images)

    # ------------------------------------------------------------------ الإعدادات
    @property
    def model(self) -> str:
        return self.settings.model or self.config.model

    @property
    def threshold(self) -> ResolvedThreshold:
        args = (self._policy_path,) if self._policy_path else ()
        return resolve_threshold(self.settings, self.model, *args, thinking_level=self.config.thinking_level)

    @property
    def policy(self) -> EnginePolicy:
        return EnginePolicy(self.threshold.value, self.settings.review_out_of_scope)

    def update_settings(self, settings: RuntimeSettings) -> None:
        self.settings_store.save(settings)
        self.settings = settings
        self.service.client.set_model(self.model)

    @property
    def districts(self) -> list[str]:
        return list(self.service.retriever.districts)

    # ------------------------------------------------------------------ التحليل والإرسال
    def analyze(self, text: str, *, district: str = "", location: str = "", image: PreparedImage | None = None,
                batch: bool = False, fresh: bool = False, citizen_words: str = "") -> AnalysisBundle:
        # عينة البيانات والتقييم يستخدمان لغة auto حتى تتطابق مفاتيح الذاكرة المؤقتة ولا تتكرر الطلبات
        r = self.service.analyze(text, district=district, location=location, image=image, batch=batch, fresh=fresh,
                                 language="auto" if batch else self.settings.language)
        # قواعد السلامة تفحص كلام المواطن الأصلي أيضًا، فلا يضيع وصف خطر عند تلخيص المحادثة
        decision = decide(r.analysis, text=f"{text}\n{citizen_words}", policy=self.policy, district=district, location=location)
        quality = score_complaint(r.analysis, has_image=image is not None, district=district, location=location)
        return AnalysisBundle(r, decision, quality, text)

    @staticmethod
    def _payload(b: AnalysisBundle) -> dict:
        return {"analysis": b.result.analysis.model_dump(), "decision": b.decision.to_dict(), "quality": b.quality.to_dict(),
                "examples": [asdict(e) for e in b.result.examples], "model": b.result.model}

    def submit(self, text: str, *, source: str, district: str = "", location: str = "",
               image: PreparedImage | None = None, citizen_words: str = "", citizen_id: str | None = None) -> Submission:
        """يحفظ البلاغ دائمًا. إن فشل Gemini يُحفظ «بانتظار التحليل» ويذهب لموظف بلا أي تصنيف مخترع.

        `citizen_words` رسائل المواطن كما كتبها في المحادثة، وتُحفظ في سجل البلاغ.
        """
        text, district, location = text.strip(), district.strip(), location.strip()
        if not text and image is None:
            raise ValueError("اكتب وصف المشكلة أو أرفق صورة.")
        base = {"text": text, "source": source, "district": district, "location": location,
                "image_path": self.images.save(image.data) if image else "", "image_dhash": image.dhash if image else "",
                "conversation": citizen_words, "citizen_id": citizen_id}
        error: GeminiError | None = None
        try:
            bundle = self.analyze(text, district=district, location=location, image=image, citizen_words=citizen_words)
            found = bundle.result.analysis
            base["district"] = district or found.district
            base["location"] = location or found.location_text
            complaint = self.store.add(**base, **self._payload(bundle))
        except GeminiError as exc:
            error = exc
            decision = failed_analysis_decision(self.policy, f"{text}\n{citizen_words}", exc.title_ar)
            complaint = self.store.add(**base, decision=decision.to_dict(), error=exc.title_ar)
        try:
            links = self.links(focus=complaint.id)
        except StorageError:      # البلاغ محفوظ، فلا نعرض للمواطن خطأ يدفعه إلى إرساله مرة ثانية
            log.warning("complaint %s saved, duplicate search skipped", complaint.id)
            links = []
        return Submission(complaint, links, error)

    def reanalyze(self, cid: str, by: str = "") -> Complaint:
        c = self._require(cid)
        photo = self.images.load(c.image_path)
        words = "\n".join(e["detail"] for e in self.store.events(cid) if e["action"] == "conversation")
        bundle = self.analyze(c.text, district=c.district, location=c.location, image=prepare_image(photo) if photo else None,
                              fresh=True, citizen_words=words)
        return self.store.set_analysis(cid, **self._payload(bundle), by=by)

    def _require(self, cid: str) -> Complaint:
        c = self.store.get(cid)
        if c is None:
            raise KeyError(f"لا يوجد بلاغ بالرقم {cid}")
        return c

    # ------------------------------------------------------------------ المحادثة
    def chat(self, turns: list[Turn]) -> GeminiResult[ChatTurnResult]:
        return self.service.chat(turns, language=self.settings.language)

    # ------------------------------------------------------------------ المكرر والمترابط
    @staticmethod
    def _item(c: Complaint) -> Item:
        return Item(c.id, c.text, c.created_at, c.district, c.final_department, c.image_dhash)

    def links(self, focus: str | None = None, include_dismissed: bool = False, rows: list[Complaint] | None = None) -> list[Link]:
        """`rows` بلاغات قُرئت قبل قليل، حتى لا تُقرأ القاعدة مرتين."""
        rows = self.store.all() if rows is None else rows
        links = find_links([self._item(c) for c in rows], focus=focus, districts=self.districts)
        if include_dismissed:
            return links
        reviews = self.store.link_reviews()
        return [x for x in links if reviews.get((*sorted((x.a, x.b)), x.kind)) != "dismissed"]

    def assess_link(self, a: str, b: str) -> GeminiResult[LinkAssessment]:
        def brief(c: Complaint) -> dict:
            return {"text": c.text, "district": c.district, "department": c.final_department,
                    "submitted_at": c.created_at.isoformat(sep=" ")}
        return self.service.assess_link(brief(self._require(a)), brief(self._require(b)))

    # ------------------------------------------------------------------ قبل وبعد
    def compare_repair(self, cid: str, after: PreparedImage, by: str = "") -> GeminiResult[RepairComparison]:
        c = self._require(cid)
        before = self.images.load(c.image_path)
        if before is None:
            raise ValueError("هذا البلاغ بلا صورة أصلية، فلا يمكن مقارنة قبل وبعد.")
        r = self.service.compare_repair(c.text, prepare_image(before), after)
        self.store.add_followup(cid, self.images.save(after.data), r.data.model_dump(), by)
        return r

    # ------------------------------------------------------------------ عينة للعرض
    def import_sample(self, n: int, progress=None) -> SampleImport:
        """يحلل بلاغات حقيقية من ملف dev بـ Gemini ويضيفها للوحة الموظف موسومة «عينة من بيانات المشروع».

        بعد تشغيل التقييم تأتي النتائج من الذاكرة المؤقتة بلا طلبات جديدة.
        """
        done = self.store.dataset_refs()
        dev = load_labeled("dev")
        todo = dev[~dev["report_id"].isin(done)].sort_values("datetime").head(n)
        added = cached = 0
        error: GeminiError | None = None
        for i, r in enumerate(todo.itertuples(), 1):
            district = r.district if isinstance(r.district, str) else ""
            try:
                bundle = self.analyze(r.text, district=district, batch=True)
            except GeminiError as exc:
                error = exc
                break
            self.store.add(text=r.text, source="dataset", source_ref=r.report_id, district=district or bundle.result.analysis.district,
                           location=bundle.result.analysis.location_text, created_at=datetime.fromisoformat(r.datetime),
                           **self._payload(bundle))
            added += 1
            cached += bundle.result.cached
            if progress:
                progress(i, len(todo))
        return SampleImport(added, cached, len(dev) - len(done) - added, error)


