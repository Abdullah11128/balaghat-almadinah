"""المتنبئ المجمّد: يحمّل النماذج والسياسة ويعيد قرارًا لكل بلاغ."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import joblib
import pandas as pd

from .config import MODELS_DIR
from .policy import REASONS_AR, Policy, apply_policy
from .rules import match_rules
from .text import has_latin, normalize_arabic

FROZEN_FILES = ["dept_model.joblib", "urgency_model.joblib", "novelty.joblib", "policy.json"]


def file_sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class Predictor:
    def __init__(self, dept_model, urgency_model, novelty, policy: Policy | None = None):
        self.dept_model = dept_model
        self.urgency_model = urgency_model
        self.novelty = novelty
        self.policy = policy or Policy()

    @classmethod
    def load(cls, models_dir: Path = MODELS_DIR, verify_manifest: bool = True) -> "Predictor":
        models_dir = Path(models_dir)
        if verify_manifest:
            verify_frozen(models_dir)
        ppath = models_dir / "policy.json"
        policy = Policy.from_dict(json.loads(ppath.read_text(encoding="utf-8"))) if ppath.exists() else Policy()
        return cls(joblib.load(models_dir / "dept_model.joblib"),
                   joblib.load(models_dir / "urgency_model.joblib"),
                   joblib.load(models_dir / "novelty.joblib"), policy)

    def raw_scores(self, texts) -> pd.DataFrame:
        texts = ["" if t is None else str(t) for t in texts]
        proba = self.dept_model.predict_proba(texts)
        classes = self.dept_model.classes_
        hits = [match_rules(t) for t in texts]
        return pd.DataFrame({
            "department_pred": classes[proba.argmax(axis=1)],
            "dept_conf": proba.max(axis=1),
            "p_urgent": self.urgency_model.predict_proba(texts)[:, 1],
            "rule_fired": [h.fired for h in hits],
            "rule_groups": ["|".join(h.groups) for h in hits],
            "novelty_sim": self.novelty.max_similarity(texts),
            "has_latin": [has_latin(t) for t in texts],
            "n_chars": [len(normalize_arabic(t)) for t in texts],
        })

    def predict(self, texts) -> pd.DataFrame:
        scores = self.raw_scores(texts)
        out = apply_policy(scores, self.policy)
        out["rule_groups"] = scores["rule_groups"]
        out["novelty_similarity"] = scores["novelty_sim"].round(4)
        return out

    def department_probabilities(self, text: str) -> dict[str, float]:
        proba = self.dept_model.predict_proba([str(text or "")])[0]
        return {c: float(p) for c, p in zip(self.dept_model.classes_, proba)}

    def explain_one(self, text: str) -> dict:
        row = self.predict([text]).iloc[0]
        reasons = [REASONS_AR[r] for r in row["review_reasons"].split("|") if r]
        return {**row.to_dict(), "reasons_ar": reasons}


def write_manifest(models_dir: Path = MODELS_DIR, extra: dict | None = None) -> dict:
    from datetime import datetime, timezone
    manifest = {"frozen_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "files": {f: file_sha256(Path(models_dir) / f) for f in FROZEN_FILES}}
    if extra:
        manifest.update(extra)
    (Path(models_dir) / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


def verify_frozen(models_dir: Path = MODELS_DIR) -> dict:
    mpath = Path(models_dir) / "manifest.json"
    if not mpath.exists():
        raise RuntimeError("لا يوجد manifest.json — شغّل التدريب والتقييم أولًا لتجميد النموذج.")
    manifest = json.loads(mpath.read_text(encoding="utf-8"))
    for f, h in manifest["files"].items():
        actual = file_sha256(Path(models_dir) / f)
        if actual != h:
            raise RuntimeError(f"الملف {f} تغيّر بعد التجميد (hash غير مطابق).")
    return manifest

