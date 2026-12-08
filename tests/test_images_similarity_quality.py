import io
from datetime import datetime, timedelta

import pandas as pd
import pytest
from PIL import Image

from balaghat.ai.errors import ImageError
from balaghat.ai.images import MAX_SIDE, image_similarity, prepare_image
from balaghat.ai.schemas import ComplaintAnalysis
from balaghat.data import load_labeled
from balaghat.quality import score_complaint
from balaghat.similarity import Item, find_links, group_links

from conftest import analysis_json, image_findings

T0 = datetime(2026, 11, 1, 9)


def item(i, text, hours=0, district="النرجس", department="الطرق والحفريات", dhash=""):
    return Item(str(i), text, T0 + timedelta(hours=hours), district, department, dhash)


def test_image_is_resized_and_stripped_of_exif(photo_bytes):
    exif = Image.Exif()
    exif[0x010E] = "secret"
    exif.get_ifd(0x8825)[1] = "N"
    p = prepare_image(photo_bytes(size=(4000, 3000), exif=exif))
    out = Image.open(io.BytesIO(p.data))
    assert max(out.size) == MAX_SIDE and len(out.getexif()) == 0 and b"secret" not in p.data
    assert prepare_image(photo_bytes(fmt="PNG")).mime_type == "image/jpeg"


@pytest.mark.parametrize("bad", [b"", b"not an image", b"%PDF-1.7 fake"])
def test_bad_images_have_clear_message(bad):
    with pytest.raises(ImageError, match="الصورة"):
        prepare_image(bad)


def test_tiny_image_is_refused(photo_bytes):
    with pytest.raises(ImageError, match="صغيرة"):
        prepare_image(photo_bytes(size=(20, 20)))


def test_image_similarity(photo_bytes):
    a, same, other = prepare_image(photo_bytes()), prepare_image(photo_bytes(quality=40)), prepare_image(photo_bytes(seed=5))
    assert image_similarity(a.dhash, same.dhash) >= 0.95 > image_similarity(a.dhash, other.dhash)
    assert image_similarity(a.dhash, "") is None


def test_duplicates_need_similar_text_place_and_time():
    a = item(1, "فيه حفرة كبيرة بالشارع بحي النرجس من أمس")
    assert find_links([a, item(2, "السلام عليكم، فيه حفره كبيرة بالشارع", 5)])[0].kind == "duplicate"
    assert not find_links([a, item(2, "فيه حفرة كبيرة بالشارع", 5, district="العليا")])
    assert not find_links([a, item(2, "فيه حفرة كبيرة بالشارع", 24 * 20)])
    assert not find_links([a, item(2, "الأسفلت متكسر ومليان تشققات", 5)])


def test_district_written_in_text_is_used():
    a, b = item(1, "فيه حفرة كبيرة بالشارع بحي النرجس", district=""), item(2, "فيه حفرة كبيرة بالشارع", 3)
    assert "نفس الحي" in find_links([a, b])[0].reasons
    assert not find_links([item(1, "فيه حفرة كبيرة بالشارع بحي العليا", district=""), b], districts=["العليا"])


def test_same_photo_links_different_wording():
    h = "0f1e2d3c4b5a6978"
    r = find_links([item(1, "حفرة خطيرة", dhash=h), item(2, "الطريق خربان قدام المدرسة", 3, dhash=h)])
    assert r[0].kind == "duplicate" and any("الصورتان" in x for x in r[0].reasons)


def test_correlation_is_between_related_departments_only():
    leak = item(1, "ماسورة مكسورة والمويه تهدر", department="المياه والصرف")
    assert find_links([leak, item(2, "الأسفلت هبط عند الإشارة", 10)])[0].kind == "correlation"
    assert not find_links([leak, item(2, "الأسفلت هبط عند الإشارة", 100)])
    assert not find_links([leak, item(2, "سيارة مهجورة", 10, department="المخالفات والتشوه البصري")])


def test_groups_merge_chains():
    links = find_links([item(i, "فيه حفرة كبيرة بالشارع", i) for i in range(3)])
    assert group_links(links) == [["0", "1", "2"]]


@pytest.mark.parametrize("split, expected", [("train", 16), ("dev", 4)])
def test_detector_finds_all_resubmissions_in_real_data(split, expected):
    """بلاغات أُعيد إرسالها بنفس النص والحي والقناة خلال ساعة."""
    df = load_labeled(split).fillna({"district": ""})
    df["dt"] = pd.to_datetime(df["datetime"])
    truth = set()
    for _, g in df.groupby(["text", "district", "channel"]):
        rows = sorted(g.itertuples(), key=lambda r: r.dt)
        truth |= {frozenset((a.report_id, b.report_id)) for a, b in zip(rows, rows[1:]) if b.dt - a.dt <= timedelta(hours=1)}
    links = find_links([Item(r.report_id, r.text, r.dt.to_pydatetime(), r.district, r.department) for r in df.itertuples()])
    assert len(truth) == expected and truth <= {frozenset((x.a, x.b)) for x in links if x.kind == "duplicate"}


def test_quality_score_is_transparent():
    a = ComplaintAnalysis.model_validate(analysis_json(missing_information=["image", "details"]))
    q = score_complaint(a, has_image=False, district="النرجس")
    assert q.score == 75 and q.missing == ["details", "image"] and len(q.advice_ar) == 2
    full = ComplaintAnalysis.model_validate(analysis_json(missing_information=[], image=image_findings()))
    assert score_complaint(full, has_image=True, location="جنب المسجد").score == 100
    vague = ComplaintAnalysis.model_validate(analysis_json(missing_information=["location", "problem_description", "details", "image"]))
    assert score_complaint(vague, has_image=False).score == 0
