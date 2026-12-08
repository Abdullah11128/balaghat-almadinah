"""إعدادات المشروع: المسارات، الأقسام، وأوزان التكلفة (افتراضية)."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
MODELS_DIR = ROOT / "models"
REPORTS_DIR = ROOT / "reports"
OUTPUTS_DIR = ROOT / "outputs"

TRAIN_CSV = DATA_DIR / "reports_train.csv"
DEV_CSV = DATA_DIR / "reports_dev.csv"
# ملف التسليم غير معنون. لا يقرؤه إلا balaghat/predict.py بعد تجميد النموذج.
TEST_CSV = DATA_DIR / "reports_test.csv"

EXPECTED_ROWS = {"train": 496, "dev": 124, "test": 155}

DEPARTMENTS = [
    "الطرق والحفريات",
    "الإنارة",
    "النظافة",
    "المياه والصرف",
    "الحدائق والأرصفة",
    "المخالفات والتشوه البصري",
    "خارج الاختصاص",
]
OUT_OF_SCOPE = "خارج الاختصاص"

ROUTE_AUTO = "auto"
ROUTE_REVIEW = "human_review"
ROUTE_LABELS_AR = {ROUTE_AUTO: "تلقائي", ROUTE_REVIEW: "مراجعة موظف"}

RANDOM_STATE = 42
CV_FOLDS = 5

# ---------------------------------------------------------------------------
# أوزان التكلفة — افتراضية بالكامل: ملف المشروع (PDF) لا يحدد أي أوزان.
# الوحدة = تكلفة إنذار خاطئ واحد (بلاغ غير عاجل عومل كعاجل).
# ---------------------------------------------------------------------------
COST_FN_URGENT = 10.0   # بلاغ عاجل مرّ كغير عاجل (أخطر خطأ)
COST_FP_URGENT = 1.0    # إنذار خاطئ
COST_WRONG_DEPT = 2.0   # بلاغ تلقائي ذهب لقسم خاطئ (تأخير وإعادة توجيه)
COST_REVIEW = 0.5       # وقت موظف لمراجعة بلاغ واحد

# قيم تحليل الحساسية
SENS_FN_WEIGHTS = [5.0, 10.0, 20.0]
SENS_REVIEW_COSTS = [0.25, 0.5, 1.0]
SENS_DEPT_COSTS = [1.0, 2.0, 4.0]
