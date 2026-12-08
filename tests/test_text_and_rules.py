import pytest

from balaghat.data import load_labeled
from balaghat.rules import match_rules, match_safety, naive_tone_predict, rules_predict
from balaghat.text import core_template, has_latin, normalize_arabic


def test_normalize_unifies_spelling_variants():
    assert normalize_arabic("حفرة") == normalize_arabic("حفره")
    assert normalize_arabic("إنارة") == normalize_arabic("اناره")
    assert normalize_arabic("@أمانة_الرياض حفرة 😡!!") == "حفره"


def test_has_latin():
    assert has_latin("street light not working قدام بيتي")
    assert not has_latin("الشارع ظلام ما فيه ولا لمبة شغالة")


def test_core_template_strips_boilerplate():
    districts = ["النظيم", "الملقا"]
    a = core_template("بلاغ: قطة ميتة بالشارع وريحتها ما تنطاق بحي النظيم من أسبوع بليز بسرعة 😡", districts)
    b = core_template("مرحبا، قطه ميتة بالشارع وريحتها ما تنطاق قدام بيتي في الملقا ولا أحد تحرك", districts)
    assert a == b == normalize_arabic("قطة ميتة بالشارع وريحتها ما تنطاق")


def test_pdf_example_triggers_risk_rule():
    hit = match_rules("سلك كهرب مكشوف عند المسجد")
    assert hit.fired and "كهرباء مكشوفة" in hit.groups


def test_tone_words_alone_do_not_trigger_rules():
    assert not match_rules("النفايات متكومة عند المسجد بليز بسرعة 😡 ولا أحد تحرك").fired


def test_rules_have_full_precision_on_train():
    tr = load_labeled("train")
    pred = rules_predict(tr["text"])
    fired = [u for u, p in zip(tr["urgent"], pred) if p]
    assert fired and all(u == 1 for u in fired)


def test_naive_tone_baseline_flags_tone():
    assert naive_tone_predict(["الحاوية مليانة بليز بسرعة"]) == [1]
    assert naive_tone_predict(["الحاوية مليانة"]) == [0]


@pytest.mark.parametrize("text", [
    "فيه حريق بالحاوية", "النار شابة بالنفايات", "المنهول مفتوح والأطفال يلعبون حوله", "فتحة صرف بدون غطا", "فتحة الصرف ما عليها غطاء",
    "تماس كهربائي بالعمود", "أسلاك الكهرب طالعة من العمود", "طاح ولدي بالحفرة", "المبنى آيل للسقوط", "والحادث صار أمس", "المويه دخلت بيتنا",
    "ريحة غاز قوية", "There is an exposed wire near the school", "a fire near the school", "The manhole cover is missing"])
def test_safety_rules_catch_plain_danger(text):
    assert match_safety(text).fired


@pytest.mark.parametrize("text", [
    "أبي أفتح محادثة معكم عن موعد النظافة", "الحاوية مكسورة وبدون غطا", "الإنارة تولع بالنهار وتطفي بالليل", "إنارة النفق خربانة",
    "الحديقة مفتوحة طول الليل", "فتحة تصريف السيول مسدودة", "ما فيها خطر بس شكلها مو حلو", "The fire hydrant is leaking", "street light not working"])
def test_safety_rules_ignore_ordinary_complaints(text):
    assert not match_safety(text).fired


def test_safety_rules_extend_baseline_rules_without_false_alarms_on_train():
    tr = load_labeled("train")
    for text, urgent in zip(tr["text"], tr["urgent"]):
        fired = match_safety(text).fired
        assert fired or not match_rules(text).fired, text
        assert not fired or urgent == 1, text
