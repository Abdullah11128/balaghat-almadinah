"""تشغيل المسار كاملًا بالترتيب: استكشاف ← تدريب ← تقييم وتجميد ← تنبؤ test."""
from __future__ import annotations

import json
import time

from . import eda, evaluate, predict, train


def main() -> None:
    t0 = time.time()
    print("1/4 استكشاف البيانات ...")
    eda.run()
    print("2/4 التدريب واختيار النموذج (train فقط) ...")
    meta = train.run()["meta"]
    print("    القسم:", meta["selected_department_model"]["name"], "| الاستعجال:", meta["selected_urgency_model"]["name"])
    print("3/4 التقييم على dev واختيار العتبات ثم التجميد ...")
    m = evaluate.run()
    print("    عتبة الاستعجال:", m["urgency_threshold"]["chosen_threshold_fn10"],
          "| سياسة المراجعة:", {k: m["routing_policy"][k] for k in ["dept_conf_threshold", "gray_band", "novelty_sim_threshold"]})
    print("4/4 توليد ملف التسليم من النموذج المجمّد ...")
    s = predict.run()
    print(json.dumps({"checks": s["checks"], "route_counts": s["route_counts"], "urgent_counts": s["urgent_counts"]},
                     ensure_ascii=False))
    print(f"تم خلال {time.time() - t0:.1f} ثانية.")


if __name__ == "__main__":
    main()
