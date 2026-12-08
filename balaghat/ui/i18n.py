"""لغة الواجهة. النص العربي في الكود هو الأصل، وهنا مقابله الإنجليزي.

‏`tr` تترجم عبارة واحدة، و`localize` تترجم عبارات قطعة HTML جاهزة واتجاهها. كلام المواطن وشرح Gemini يبقيان كما كُتبا.
"""
from __future__ import annotations

import html
import re

from .phrases_en import PATTERNS, PHRASES

_COMPILED = [(re.compile(k, re.S), v) for k, v in PATTERNS]
_TAG = re.compile(r"(<[^>]*>)")
_ATTR = re.compile(r'\b(title|alt|aria-label|placeholder)="([^"]*)"')
_MARKS = "‎‏"


def _listed(text: str) -> str:
    """قيمة داخل عبارة، أو قائمة منها مفصولة بفاصلة عربية. قائمة فيها كلام بلا مقابل تبقى كما كُتبت."""
    if text in PHRASES:          # عبارة كاملة فيها فاصلة، لا قائمة
        return PHRASES[text]
    items = text.split("، ")
    english = [tr(x, "en") for x in items]
    return ", ".join(english) if all(a != b or a.isascii() for a, b in zip(items, english)) else tr(text, "en") if len(items) == 1 else text


def tr(text: str, lang: str) -> str:
    """العبارة بلغة الواجهة. عبارة بلا مقابل تعود كما هي."""
    if lang != "en" or not text:
        return text
    key = text.strip()
    bare = key.translate({ord(m): None for m in _MARKS})
    for k in (key, bare):
        if k in PHRASES:
            return text.replace(key, PHRASES[k], 1)
    for pattern, english in _COMPILED:
        if m := pattern.fullmatch(bare):
            parts = [_listed(g) if g else "" for g in m.groups()]
            return text.replace(key, english.format(*parts), 1)
    return text


def localize(fragment: str, lang: str) -> str:
    if lang != "en":
        return fragment

    def attr(m: re.Match) -> str:
        return f'{m[1]}="{html.escape(tr(html.unescape(m[2]), lang), quote=True)}"'
    out = []
    for i, part in enumerate(_TAG.split(fragment)):
        if i % 2:
            out.append(_ATTR.sub(attr, part.replace('dir="rtl"', 'dir="ltr"')))
        else:
            out.append(html.escape(tr(html.unescape(part), lang), quote=True) if part.strip() else part)
    return "".join(out)
