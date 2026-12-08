"""قواعد خطر دقيقة (عالية الدقة) لرفع البلاغ إلى «عاجل».

مصدر القواعد: مصطلحات استُخرجت آليًا من ملف التدريب فقط (كل مصطلح ظهر 4 مرات على
الأقل وكانت نسبة الاستعجال معه ≥ 95% في التدريب — راجع mine_risk_terms)، ثم أُبقي منها
يدويًا ما يصف خطرًا ماديًا بحد ذاته (كهرباء مكشوفة، حريق، حادث، سقوط، حفرة بلا حواجز،
غرق) وحُذفت كلمات القوالب العامة مثل «الشركه» و«حقت» و«المكان».
أُضيفت عبارة «كاد يطيح» لأنها عبارة تصعيد ظهرت في التدريب (مرتان، 100% عاجل)،
و«سلك كهرب» مذكورة صراحة في ملف المشروع.

تُقيَّم القواعد على dev فقط؛ ولا تُشتق من ملف التسليم.

في هذا الملف مجموعتان منفصلتان عمدًا:
- RISK_RULES و match_rules: قواعد النموذج الأساسي المجمّد. تغييرها يغيّر outputs/submission.csv، فلا تُعدَّل.
- SAFETY_PATTERNS و match_safety: قواعد محرك القرار مع Gemini. أوسع، لأن دورها التقاط خطر فات Gemini،
  وأثرها إرسال البلاغ إلى موظف فقط. كُتبت من أوصاف أخطار عامة، وضُبطت على ملف التدريب وحده.
"""
from __future__ import annotations

import collections
import re
from dataclasses import dataclass

import pandas as pd

from .text import normalize_arabic

# المجموعة -> عبارات (بعد التطبيع؛ مطابقة جزئية داخل النص)
RISK_RULES: dict[str, list[str]] = {
    "حادث أو إصابة": ["حادث", "كاد يطيح"],
    "خطر على المشاة أو المركبات": ["خطر علي", "تنحرف"],
    "كهرباء مكشوفة": ["سلك كهرب", "مكشوف"],
    "حريق أو دخان": ["تحترق", "دخان"],
    "جسم ساقط": ["طايح"],
    "حفرة خطرة": ["بدون حواجز", "حفره عميقه"],
    "فتحة صرف مكشوفة": ["المنهول مفقود"],
    "غرق أو طفح داخل المنازل": ["دخلت البيوت", "علقت"],
}

# أساس ساذج للمقارنة: كلمات «النبرة» التي يستخدمها المبلّغ للاستعجال
NAIVE_TONE_TERMS = ["بسرعه", "ولا احد تحرك", "وش دوركم"]
NAIVE_TONE_RAW = ["😡"]


@dataclass
class RuleHit:
    fired: bool
    groups: list[str]
    terms: list[str]


def match_rules(text: str) -> RuleHit:
    t = normalize_arabic(text)
    groups, terms = [], []
    for group, phrases in RISK_RULES.items():
        hit = [p for p in phrases if p in t]
        if hit:
            groups.append(group)
            terms.extend(hit)
    return RuleHit(bool(groups), groups, terms)


# --------------------------------------------------------------------------- قواعد محرك القرار
# كلمات عربية بعد التطبيع. «‎^» في أول الكلمة تعني بداية كلمة مع السوابق المعتادة (و، ف، ب، ل، ال…)،
# فتُطابق «والحادث» ولا تُطابق «محادثة».
_START = r"(?<!\w)(?:[وف]?(?:[بلك]?ال|لل|[بلك])?)"
_GAP = r"\w*(?: \w+){0,3} "                       # بقية الكلمة ثم ثلاث كلمات على الأكثر
_OPENING = r"(?:منهول|منهل|مناهل|مناهيل|بالوع|بلاع|بيار|خزان|بير|حفر|فتحه|فتحات|غرفه تفتيش)"
_WIRE = r"(?:سلك|اسلاك|سلوك|كيبل|كيابل|كابل|كابلات)"
_HOME = r"(?:ال)?(?:بيت|بيوت|منزل|منازل|عماره|شقه|شقق)"
_PERSON = r"(?:ال)?(?:طفل|اطفال|ولد|عيال|بنت|رجال|حرمه|شخص|ناس|عامل|شايب|واحد)"

_SAFETY_SOURCE: dict[str, list[str]] = {
    "حادث أو إصابة": [
        r"^(?:حادث|حوادث)", r"^(?:كاد|كادت) (?:\w+ )?[يت]طيح", r"^(?:اصابه|اصابات|مصاب|انصاب|تصاوب|اسعاف|دهس|دعس)",
        rf"^(?:طاح|طاحت|سقط|سقطت)(?: \w+){{0,2}} {_PERSON}", rf"{_PERSON}(?: \w+){{0,2}} (?:طاح|طاحت|سقط|سقطت)\b",
        r"\b(?:accidents?|injur(?:y|ies|ed)|got hurt)\b", r"\b(?:child|kid|someone|person|man|woman|boy|girl)(?: \w+){0,2} fell\b"],
    "خطر على المشاة أو المركبات": [
        r"^خطره? (?:علي|لل|ل\w)", r"تنحرف", r"\bdanger(?:ous)? (?:to|for)\b", r"\bcars?(?: \w+){0,2} swerv"],
    "كهرباء مكشوفة": [
        r"سلك كهرب", r"مكشوف", rf"^{_WIRE}{_GAP}(?:مقطوع|طالع|متدلي|مدلي|عاري|عريان|ظاهر)",
        r"^ت?ماس (?:ال)?كهرب", r"^(?:شرار|شرر\b|صعق|تكهرب|يكهرب)",
        r"\b(?:exposed|bare|live|hanging|fallen|loose)(?: \w+){0,2} (?:wir(?:e|es|ing)|cables?)\b",
        r"\b(?:wires?|wiring|cables?)(?: \w+){0,3} (?:exposed|hanging|sparking)\b", r"\b(?:electric shock|sparks|electrocuted)\b"],
    "حريق أو دخان": [
        r"^[تيم]حترق", r"^احترق", r"^(?:حريق|حريقه|حرايق|نار|نيران|دخان)\b", r"^دخان", r"^(?:انفجار|تسرب غاز|تسريب غاز|ريحه غاز)",
        r"\bfires?\b(?! (?:hydrant|station|extinguisher|department))", r"\b(?:smoke|burning|explosion|gas leak|smell of gas)\b"],
    "جسم ساقط": [
        r"طايح", r"^ساقط", r"للسقوط", r"^(?:بيطيح|بتطيح)", r"^(?:انهار|انهيار|منهار)",
        r"\b(?:fallen|collapsed|collapsing)\b", r"\babout to (?:fall|collapse)\b"],
    "حفرة خطرة": [r"بدون حواجز", r"^حفر\w* عميقه", r"\bdeep (?:hole|pit|excavation)\b", r"\bwithout (?:any )?barriers?\b"],
    "فتحة مكشوفة": [
        rf"^{_OPENING}{_GAP}(?:مفتوح|مفقود|مسروق)", rf"^{_OPENING}{_GAP}(?:بدون|بلا|دون|من غير) (?:ال)?غطا",
        rf"^{_OPENING}{_GAP}ما (?:عليه|عليها|له|لها|فيه|فيها) (?:ال)?غطا",
        r"\b(?:open|uncovered|missing)(?: \w+){0,2} manhole\b", r"\bmanhole(?: \w+){0,4} (?:open|missing|uncovered|no cover|without)\b"],
    "غرق أو طفح داخل المنازل": [
        rf"^(?:مويه|مياه|ماء|مجاري|صرف|سيل|سيول|طفح)(?: \w+){{0,3}} و?[تي]?دخلت? (?:علي |ل)?{_HOME}", r"دخلت البيوت",
        r"علقت", r"^(?:سيار|باص)\w*(?: \w+){0,2} (?:عالق|غرق|غارق|محتجز)",
        r"\b(?:water|sewage|flood)(?: \w+){0,4} (?:into|inside|entering|entered)(?: \w+){0,2} (?:houses?|homes?|buildings?)\b",
        r"\b(?:cars?|people)(?: \w+){0,2} (?:trapped|stuck)\b"],
}
SAFETY_PATTERNS = {g: [re.compile(_START + p[1:] if p.startswith("^") else p) for p in ps] for g, ps in _SAFETY_SOURCE.items()}


def match_safety(text: str) -> RuleHit:
    """قواعد محرك القرار. النفي لا يُفهم («ما فيه دخان» تُرصد)، وأسوأ أثر لذلك مراجعة موظف إضافية."""
    t = normalize_arabic(text)
    groups, terms = [], []
    for group, patterns in SAFETY_PATTERNS.items():
        hit = [m.group(0).strip() for p in patterns if (m := p.search(t))]
        if hit:
            groups.append(group)
            terms.extend(hit)
    return RuleHit(bool(groups), groups, terms)


def rules_predict(texts) -> list[int]:
    return [int(match_rules(t).fired) for t in texts]


def naive_tone_predict(texts) -> list[int]:
    out = []
    for raw in texts:
        t = normalize_arabic(raw)
        out.append(int(any(p in t for p in NAIVE_TONE_TERMS) or any(e in str(raw) for e in NAIVE_TONE_RAW)))
    return out


def mine_risk_terms(train: pd.DataFrame, min_support: int = 4, min_precision: float = 0.95) -> pd.DataFrame:
    """يستخرج من التدريب فقط كلمات/ثنائيات ترتبط بالاستعجال بدقة عالية (للتوثيق والشفافية)."""
    cnt: collections.Counter = collections.Counter()
    urg: collections.Counter = collections.Counter()
    for text, u in zip(train["text"], train["urgent"]):
        w = normalize_arabic(text).split()
        grams = set(w) | {a + " " + b for a, b in zip(w, w[1:])}
        for g in grams:
            cnt[g] += 1
            urg[g] += int(u)
    rows = [
        {"term": g, "support": cnt[g], "urgent_rate": urg[g] / cnt[g]}
        for g in cnt
        if cnt[g] >= min_support and urg[g] / cnt[g] >= min_precision
    ]
    return pd.DataFrame(rows).sort_values(["support", "term"], ascending=[False, True]).reset_index(drop=True)
