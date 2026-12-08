"""كشف البلاغات المكررة والحوادث المترابطة.

النتائج اقتراحات يتحقق منها موظف. لا يُحذف أو يُدمج أي بلاغ أصلي.
"""
from __future__ import annotations

import itertools
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import datetime

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from .ai.images import image_similarity
from .text import core_template, extract_district, normalize_arabic

DUPLICATE_THRESHOLD = 0.75
DUPLICATE_WINDOW_DAYS = 14
CORRELATION_WINDOW_HOURS = 72

# أزواج أقسام بينها تأثير مادي معروف يمكن لموظف التحقق منه ميدانيًا
RELATED_DEPARTMENTS = {
    frozenset({"المياه والصرف", "الطرق والحفريات"}): "تسرب المياه قد يضعف طبقة الطريق، والحفريات قد تكسر المواسير.",
    frozenset({"المياه والصرف", "الحدائق والأرصفة"}): "تسرب المياه قد يسبب هبوط الأرصفة أو يضر الأشجار.",
    frozenset({"المياه والصرف", "النظافة"}): "تراكم النفايات قد يسد مصارف المياه.",
    frozenset({"الطرق والحفريات", "الإنارة"}): "الحفريات قد تقطع كابلات الإنارة.",
}


@dataclass(frozen=True)
class Item:
    """أقل ما يلزم من البلاغ للمقارنة."""

    id: str
    text: str
    created_at: datetime
    district: str = ""
    department: str = ""
    image_dhash: str = ""


@dataclass(frozen=True)
class Link:
    a: str
    b: str
    kind: str                 # duplicate أو correlation
    score: float
    reasons: tuple[str, ...]


def _known_districts(items: Iterable[Item]) -> list[str]:
    return sorted({i.district for i in items if i.district})


def text_similarity_matrix(texts: list[str], districts: list[str]) -> np.ndarray:
    """تشابه حرفي على لبّ الشكوى. بلا IDF حتى لا تتغير درجة زوجٍ ما بإضافة بلاغات أخرى."""
    cores = [core_template(t, districts) or normalize_arabic(t) or "؟" for t in texts]
    vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), sublinear_tf=True, use_idf=False)
    m = vec.fit_transform(cores)
    return np.asarray((m @ m.T).todense())


def _hours(a: Item, b: Item) -> float:
    return abs((a.created_at - b.created_at).total_seconds()) / 3600


def _duplicate(a: Item, b: Item, text_sim: float) -> Link | None:
    hours = _hours(a, b)
    if hours > DUPLICATE_WINDOW_DAYS * 24:
        return None
    da, db = normalize_arabic(a.district), normalize_arabic(b.district)
    if da and db and da != db:
        return None
    img = image_similarity(a.image_dhash, b.image_dhash)
    same_place = bool(da and da == db)
    time_score = max(0.0, 1 - hours / (DUPLICATE_WINDOW_DAYS * 24))
    score = 0.65 * text_sim + 0.25 * (1.0 if same_place else 0.15) + 0.10 * time_score
    reasons = [f"تشابه النص {text_sim:.0%}"]
    reasons.append("نفس الحي" if same_place else "الحي غير محدد في أحد البلاغين")
    reasons.append(f"الفارق {hours:.0f} ساعة" if hours >= 1 else f"الفارق {hours * 60:.0f} دقيقة")
    if img is not None and img >= 0.9:
        score = max(score, 0.9)
        reasons.append("الصورتان متشابهتان جدًا")
    return Link(a.id, b.id, "duplicate", round(min(score, 1.0), 3), tuple(reasons)) if score >= DUPLICATE_THRESHOLD else None


def _correlation(a: Item, b: Item) -> Link | None:
    hours = _hours(a, b)
    da, db = normalize_arabic(a.district), normalize_arabic(b.district)
    why = RELATED_DEPARTMENTS.get(frozenset({a.department, b.department}))
    if not why or not da or da != db or hours > CORRELATION_WINDOW_HOURS:
        return None
    return Link(a.id, b.id, "correlation", round(1 - hours / (CORRELATION_WINDOW_HOURS * 2), 3),
                (why, f"نفس الحي: {a.district}", f"الفارق {hours:.0f} ساعة"))


def find_links(items: list[Item], focus: str | None = None, districts: Iterable[str] = ()) -> list[Link]:
    """كل الأزواج المحتملة، أو أزواج بلاغ واحد فقط عند تحديد `focus`."""
    if len(items) < 2:
        return []
    known = sorted({*_known_districts(items), *districts})
    items = [i if i.district else replace(i, district=extract_district(i.text, known)) for i in items]
    sims = text_similarity_matrix([i.text for i in items], known)
    links = []
    for i, j in itertools.combinations(range(len(items)), 2):
        a, b = items[i], items[j]
        if focus is not None and focus not in (a.id, b.id):
            continue
        link = _duplicate(a, b, float(sims[i, j])) or _correlation(a, b)
        if link:
            links.append(link)
    return sorted(links, key=lambda x: (x.kind != "duplicate", -x.score, x.a, x.b))


def group_links(links: Iterable[Link]) -> list[list[str]]:
    """يجمع المعرّفات المتصلة في مجموعات."""
    parent: dict[str, str] = {}

    def root(x: str) -> str:
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for link in links:
        parent[root(link.a)] = root(link.b)
    groups: dict[str, list[str]] = {}
    for x in parent:
        groups.setdefault(root(x), []).append(x)
    return sorted((sorted(g) for g in groups.values()), key=lambda g: (-len(g), g[0]))
