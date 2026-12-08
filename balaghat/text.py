"""تطبيع النص العربي وأدوات نصية مساعدة."""
from __future__ import annotations

import re
import unicodedata

_DIACRITICS = re.compile(r"[ؐ-ًؚ-ٰٟۖ-ۭ]")
_TATWEEL = "ـ"
_MENTION = re.compile(r"@\S+")
_NON_WORD = re.compile(r"[^\w\s]", flags=re.UNICODE)
_SPACES = re.compile(r"\s+")
_LATIN = re.compile(r"[A-Za-z]")
_ARABIC = re.compile(r"[؀-ۿ]")


def normalize_arabic(text: str) -> str:
    """تطبيع بسيط: يوحّد أشكال الألف والتاء المربوطة والياء ويحذف التشكيل والرموز.

    مثال: «حفره» و«حفرة» تصبحان «حفره»، و«إناره» و«إنارة» تصبحان «اناره».
    """
    if text is None:
        return ""
    t = unicodedata.normalize("NFKC", str(text))
    t = _MENTION.sub(" ", t)
    t = _DIACRITICS.sub("", t).replace(_TATWEEL, "")
    t = re.sub("[أإآٱ]", "ا", t)
    t = t.replace("ة", "ه").replace("ى", "ي")
    t = t.replace("ؤ", "و").replace("ئ", "ي")
    t = t.lower()
    t = _NON_WORD.sub(" ", t)  # يحذف الإيموجي وعلامات الترقيم
    t = t.replace("_", " ")
    return _SPACES.sub(" ", t).strip()


def has_latin(text: str) -> bool:
    """هل يحتوي النص حروفًا لاتينية؟ (النموذج مدرّب على نصوص عربية فقط)."""
    return bool(_LATIN.search(str(text or "")))


def latin_ratio(text: str) -> float:
    """نسبة الحروف اللاتينية إلى مجموع الحروف العربية واللاتينية."""
    s = str(text or "")
    lat = len(_LATIN.findall(s))
    ara = len(_ARABIC.findall(s))
    return lat / (lat + ara) if (lat + ara) else 0.0


# ---------------------------------------------------------------------------
# استخراج «قالب البلاغ» — أداة استكشاف فقط (لا تُستخدم في النموذج).
# العبارات الجاهزة أدناه مستخرجة من ملف التدريب.
# ---------------------------------------------------------------------------
_PREFIXES = [
    "السلام عليكم", "مرحبا", "لو سمحتوا", "يا امانه", "بلاغ", "امانه الرياض",
    "الله يعطيكم العافيه",
]
_LOCATION_MARKERS = [
    "قدام بيتي في", "عند مسجد حي", "جنب مدرسه", "بالشارع العام في", "في حي", "بحي", "في",
]
_DURATIONS = ["من امس", "من يومين", "من اسبوع", "صار لها شهر"]
_ESCALATIONS = [
    "وصار فيه حادث اليوم", "وخطر علي الاطفال والمشاه", "والسيارات قاعده تنحرف عشانه",
    "وكاد يطيح فيها طفل",
]
_TONES = [
    "ولا احد تحرك", "بليز بسرعه", "ياليت تتحركون", "الله يعافيكم", "وش دوركم", "وشكرا",
]


def core_template(text: str, districts: list[str]) -> str:
    """يحذف التحية والموقع والمدة ونبرة الاستعجال وعبارات التصعيد ليبقى «لبّ» الشكوى."""
    t = normalize_arabic(text)
    dist = sorted({normalize_arabic(d) for d in districts if d}, key=len, reverse=True)
    for p in _PREFIXES:
        if t.startswith(p + " ") or t == p:
            t = t[len(p):].strip()
    if dist:
        d_alt = "|".join(re.escape(d) for d in dist)
        m_alt = "|".join(re.escape(m) for m in _LOCATION_MARKERS)
        t = re.sub(rf"\b(?:{m_alt})\s+(?:{d_alt})\b", " ", t)
    for group in (_DURATIONS, _ESCALATIONS, _TONES):
        for p in group:
            t = t.replace(p, " ")
    return _SPACES.sub(" ", t).strip()


def extract_district(text: str, districts: list[str]) -> str:
    """يستخرج اسم الحي من النص إذا سبقته عبارة موقع مثل «في حي» أو «جنب مدرسة»."""
    t = normalize_arabic(text)
    by_norm = {normalize_arabic(d): d for d in districts if d}
    if not by_norm:
        return ""
    m_alt = "|".join(re.escape(m) for m in [*_LOCATION_MARKERS, "حي"])
    d_alt = "|".join(re.escape(d) for d in sorted(by_norm, key=len, reverse=True))
    m = re.search(rf"\b(?:{m_alt})\s+({d_alt})\b", t)
    return by_norm[m.group(1)] if m else ""


ESCALATION_PHRASES = _ESCALATIONS
TONE_PHRASES = _TONES
