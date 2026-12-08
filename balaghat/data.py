"""تحميل البيانات مع تحقق من الشكل. ملف التسليم له دالة مستقلة."""
from __future__ import annotations

import pandas as pd

from .config import DEPARTMENTS, DEV_CSV, EXPECTED_ROWS, TEST_CSV, TRAIN_CSV

BASE_COLS = ["report_id", "datetime", "channel", "district", "has_photo", "text"]
LABEL_COLS = ["department", "urgent"]


def _read(path) -> pd.DataFrame:
    return pd.read_csv(path, dtype={"report_id": str, "district": str, "text": str}, keep_default_na=True)


def load_labeled(split: str) -> pd.DataFrame:
    """يحمّل train أو dev (المعنونين فقط)."""
    path = {"train": TRAIN_CSV, "dev": DEV_CSV}[split]
    df = _read(path)
    assert list(df.columns) == BASE_COLS + LABEL_COLS, f"أعمدة غير متوقعة في {split}: {list(df.columns)}"
    assert len(df) == EXPECTED_ROWS[split], f"{split}: {len(df)} صفًا بدل {EXPECTED_ROWS[split]}"
    assert df["report_id"].is_unique
    assert set(df["department"]) <= set(DEPARTMENTS), set(df["department"]) - set(DEPARTMENTS)
    assert set(df["urgent"].unique()) <= {0, 1}
    df["text"] = df["text"].fillna("")
    return df


def load_unlabeled_test() -> pd.DataFrame:
    """يحمّل ملف التسليم غير المعنون. يُستدعى فقط بعد تجميد النموذج (predict.py)
    أو لوصف البيانات وصفًا إحصائيًا (eda.py) دون أي أثر على التدريب."""
    df = _read(TEST_CSV)
    assert list(df.columns) == BASE_COLS, f"أعمدة غير متوقعة في test: {list(df.columns)}"
    assert len(df) == EXPECTED_ROWS["test"], f"test: {len(df)} صفًا بدل {EXPECTED_ROWS['test']}"
    assert df["report_id"].is_unique
    df["text"] = df["text"].fillna("")
    return df
