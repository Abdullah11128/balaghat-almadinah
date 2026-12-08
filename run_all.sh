#!/usr/bin/env bash
# تشغيل كامل على macOS/Linux: بيئة افتراضية ← تثبيت ← استكشاف/تدريب/تقييم/تسليم ← اختبارات ← عرض تقديمي.
set -euo pipefail
cd "$(dirname "$0")"

PY="${PYTHON:-python3}"
if [ ! -d .venv ]; then
  "$PY" -m venv .venv
fi
# shellcheck disable=SC1091
source .venv/bin/activate
python -m pip install --upgrade pip -q
python -m pip install -r requirements.txt -q

python -m balaghat.pipeline
python -m pytest -q
if command -v node >/dev/null 2>&1 && node -e "require('pptxgenjs')" >/dev/null 2>&1; then
  node presentation/make_presentation.js
else
  echo "تخطي إعادة بناء العرض: يتطلب Node.js و pptxgenjs (npm install pptxgenjs). الملف الجاهز موجود في presentation/."
fi

echo ""
echo "تم. لتشغيل الواجهة محليًا:  source .venv/bin/activate && python app.py"
echo "ثم افتح: http://127.0.0.1:7860"
