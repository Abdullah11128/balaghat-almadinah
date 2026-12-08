"""استرجاع عدد قليل من بلاغات التدريب المشابهة لإرسالها أمثلةً مع الطلب.

لا يُرسل ملف التدريب كاملًا، ولا تُستخدم أي بيانات من dev أو test.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer

from ..data import load_labeled
from ..text import core_template, normalize_arabic


@dataclass(frozen=True)
class Example:
    report_id: str
    text: str
    department: str
    urgent: bool
    similarity: float

    def for_prompt(self) -> dict:
        return {"text": self.text, "department": self.department, "urgency": "urgent" if self.urgent else "non_urgent"}


class ExampleRetriever:
    """فهرس تشابه حرفي على «لبّ» الشكوى. ‏`exclude` يمنع استخدام قالب بعينه (للتحقق بلا تسرّب)."""

    def __init__(self, train: pd.DataFrame | None = None, k: int = 6):
        train = load_labeled("train") if train is None else train
        self.k = k
        self.districts = sorted(train["district"].dropna().unique())
        self._rows = train[["report_id", "text", "department", "urgent"]].reset_index(drop=True)
        self.templates = [self.template(t) for t in self._rows["text"]]
        self._vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), sublinear_tf=True)
        self._matrix = self._vec.fit_transform(self.templates)

    def template(self, text: str) -> str:
        return core_template(text, self.districts) or normalize_arabic(text)

    def similar(self, text: str, k: int | None = None, exclude: frozenset[str] | set[str] = frozenset()) -> list[Example]:
        k = self.k if k is None else k
        if k <= 0 or not normalize_arabic(text):
            return []
        sims = np.asarray((self._matrix @ self._vec.transform([self.template(text)]).T).todense()).ravel()
        out, seen = [], set()
        for i in np.argsort(-sims, kind="stable"):
            if sims[i] <= 0 or len(out) >= k:
                break
            row, tpl = self._rows.iloc[i], self.templates[i]
            key = (tpl, int(row.urgent))
            if tpl in exclude or key in seen:
                continue
            seen.add(key)
            out.append(Example(str(row.report_id), row.text, row.department, bool(row.urgent), round(float(sims[i]), 3)))
        return out
