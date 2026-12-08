"""أخطاء Gemini برسائل عربية واضحة. لا تحتوي الرسائل على المفتاح أبدًا."""
from __future__ import annotations

SETUP_STEPS_AR = (
    "1. أنشئ مفتاحًا من Google AI Studio: https://aistudio.google.com/apikey\n"
    "2. انسخ الملف ‎.env.example‎ إلى ‎.env‎ داخل مجلد المشروع.\n"
    "3. ضع المفتاح في السطر GEMINI_API_KEY=... ثم احفظ الملف.\n"
    "4. أعد تشغيل التطبيق."
)


class GeminiError(Exception):
    """الأصل لكل أخطاء Gemini. ‏`retryable` تحدد هل تفيد إعادة المحاولة."""

    code = "gemini_error"
    title_ar = "تعذّر الاتصال بـ Gemini"
    hint_ar = "أعد المحاولة بعد قليل."
    retryable = False

    def __init__(self, detail: str = "", *, retry_after: float | None = None):
        super().__init__(detail or self.title_ar)
        self.detail = detail
        self.retry_after = retry_after

    def message_ar(self) -> str:
        return f"{self.title_ar}. {self.hint_ar}"


class MissingApiKey(GeminiError):
    code = "missing_key"
    title_ar = "مفتاح Gemini غير موجود"
    hint_ar = "أضف المفتاح إلى ملف ‎.env‎ ثم أعد تشغيل التطبيق."


class InvalidApiKey(GeminiError):
    code = "invalid_key"
    title_ar = "مفتاح Gemini غير صالح أو لا يملك الصلاحية"
    hint_ar = "تأكد من نسخ المفتاح كاملًا، ومن أن مشروعه مفعّل في Google AI Studio."


class SdkMissing(GeminiError):
    code = "sdk_missing"
    title_ar = "مكتبة google-genai غير مثبتة"
    hint_ar = "نفّذ: python -m pip install -r requirements.txt"


class ModelNotFound(GeminiError):
    code = "model_not_found"
    title_ar = "النموذج المختار غير متاح"
    hint_ar = "اختر نموذجًا آخر من الإعدادات أو غيّر GEMINI_MODEL."


class RateLimited(GeminiError):
    code = "rate_limited"
    title_ar = "وصلت إلى حد الطلبات في الدقيقة"
    hint_ar = "انتظر دقيقة ثم أعد المحاولة."
    retryable = True


class QuotaExhausted(GeminiError):
    code = "quota_exhausted"
    title_ar = "انتهت حصة اليوم من طلبات Gemini"
    hint_ar = "انتظر تجدد الحصة، أو اختر نموذجًا بحصة أكبر، أو فعّل الفوترة في مشروعك."


class LocalDailyLimit(GeminiError):
    code = "local_daily_limit"
    title_ar = "بلغ التطبيق حد الطلبات اليومي الذي ضبطته"
    hint_ar = "ارفع GEMINI_DAILY_REQUEST_LIMIT في ملف ‎.env‎ إن كانت حصتك تسمح."


class RequestTimeout(GeminiError):
    code = "timeout"
    title_ar = "استغرق Gemini وقتًا أطول من المسموح"
    hint_ar = "أعد المحاولة، أو ارفع GEMINI_TIMEOUT_SECONDS."
    retryable = True


class NetworkError(GeminiError):
    code = "network"
    title_ar = "لا يمكن الوصول إلى خوادم Gemini"
    hint_ar = "تحقق من اتصال الإنترنت أو إعدادات الشبكة."
    retryable = True


class ServerError(GeminiError):
    code = "server_error"
    title_ar = "خدمة Gemini غير متاحة مؤقتًا"
    hint_ar = "أعد المحاولة بعد دقيقة."
    retryable = True


class BadRequest(GeminiError):
    code = "bad_request"
    title_ar = "رفض Gemini الطلب"
    hint_ar = "قد لا يدعم النموذج المختار أحد الإعدادات، مثل GEMINI_THINKING_LEVEL."


class ContentBlocked(GeminiError):
    code = "blocked"
    title_ar = "امتنع Gemini عن معالجة هذا المحتوى"
    hint_ar = "أعد صياغة البلاغ، أو أرسله ليراجعه موظف."


class InvalidModelResponse(GeminiError):
    code = "invalid_response"
    title_ar = "أعاد Gemini ردًا غير مكتمل أو غير مطابق للصيغة"
    hint_ar = "أعد المحاولة. لم يُستخدم الرد في أي قرار."
    retryable = True


class ImageError(ValueError):
    """صورة غير صالحة. الرسالة عربية وجاهزة للعرض."""
