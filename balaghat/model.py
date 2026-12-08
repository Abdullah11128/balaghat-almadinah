"""تعريف النماذج: خطوط الأساس والنموذج الرئيسي (TF-IDF حروفي + كلمي مع انحدار لوجستي)."""
from __future__ import annotations

import numpy as np
from sklearn.dummy import DummyClassifier
from sklearn.feature_extraction.text import CountVectorizer, TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.naive_bayes import MultinomialNB
from sklearn.pipeline import FeatureUnion, Pipeline

from .config import RANDOM_STATE
from .text import core_template, normalize_arabic


def _features(kind: str):
    char = TfidfVectorizer(preprocessor=normalize_arabic, analyzer="char_wb", ngram_range=(2, 5),
                           sublinear_tf=True, min_df=1)
    word = TfidfVectorizer(preprocessor=normalize_arabic, analyzer="word", ngram_range=(1, 2),
                           sublinear_tf=True, min_df=1, token_pattern=r"(?u)\b\w+\b")
    if kind == "char":
        return char
    if kind == "word":
        return word
    if kind == "char+word":
        return FeatureUnion([("char", char), ("word", word)])
    raise ValueError(kind)


def text_lr(kind: str = "char+word", C: float = 5.0, balanced: bool = True) -> Pipeline:
    return Pipeline([
        ("features", _features(kind)),
        ("clf", LogisticRegression(C=C, max_iter=5000, class_weight="balanced" if balanced else None,
                                   random_state=RANDOM_STATE)),
    ])


def majority_baseline() -> DummyClassifier:
    return DummyClassifier(strategy="most_frequent")


def nb_word_baseline() -> Pipeline:
    return Pipeline([
        ("features", CountVectorizer(preprocessor=normalize_arabic, token_pattern=r"(?u)\b\w+\b")),
        ("clf", MultinomialNB()),
    ])


class NoveltyScorer:
    """يقيس مدى «جِدّة» البلاغ مقارنة ببلاغات التدريب.

    يُحسب على «لبّ» الشكوى (بعد حذف التحية والموقع والمدة والنبرة) بتمثيل حروفي،
    ويعيد أعلى تشابه جيبي مع أي بلاغ تدريب (1 = مطابق، 0 = لا تشابه).
    """

    def __init__(self, districts: list[str]):
        self.districts = list(districts)
        self.vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)
        self._train = None

    def _cores(self, texts):
        return [core_template(t, self.districts) or normalize_arabic(t) for t in texts]

    def fit(self, texts):
        self._train = self.vec.fit_transform(self._cores(texts))
        return self

    def max_similarity(self, texts) -> np.ndarray:
        X = self.vec.transform(self._cores(texts))
        return cosine_similarity(X, self._train).max(axis=1)
