"""نقطة تشغيل «بلاغات المدينة»: python app.py

على جهازك يعمل محليًا فقط على 127.0.0.1. وعلى الاستضافة يضبط render.yaml المتغير BALAGHAT_PUBLIC=1 فيستقبل الزوار.
مشروع تعليمي، وليس أداة حقيقية لقرارات الطوارئ.
"""
from __future__ import annotations

import logging
import os
import sys

import uvicorn

from balaghat.ai.errors import SETUP_STEPS_AR
from balaghat.settings import SupabaseConfig, is_public
from balaghat.store import StorageError
from balaghat.web import create_app
from balaghat.workflow import ComplaintDesk



def address() -> tuple[str, int, str]:
    """المضيف والمنفذ ورابط التطبيق كما يفتحه الناس."""
    if is_public():
        port = int(os.environ.get("PORT", "10000"))
        return "0.0.0.0", port, os.environ.get("RENDER_EXTERNAL_URL", "").rstrip("/") or f"http://0.0.0.0:{port}"
    port = int(os.environ.get("BALAGHAT_PORT", "7860"))
    return "127.0.0.1", port, f"http://127.0.0.1:{port}"


def links(base: str, setup_code: str) -> str:
    out = f"\nبوابة المواطن:  {base}/citizen\nبوابة الموظف:  {base}/staff\n"
    if setup_code:
        out += f"\nلا يوجد مدير بعد. أنشئ حسابه من هذا الرابط، ولا ترسله لأحد:\n{base}/staff/setup?code={setup_code}\n"
    return out + "\nلإيقاف التطبيق اضغط Ctrl+C\n"


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")       # حتى تظهر العربية في نافذة Windows
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    public, (host, port, base) = is_public(), address()
    try:
        if public and SupabaseConfig.from_env() is None:      # ملفات الاستضافة تُمسح عند كل إعادة تشغيل
            raise StorageError("النسخة المنشورة تحتاج Supabase لحفظ البلاغات", "أضف متغيرات SUPABASE_ الأربعة في إعدادات الاستضافة.")
        desk = ComplaintDesk.from_env()
        setup_code = desk.accounts.setup_code
    except StorageError as exc:      # لا نرجع للحفظ المحلي بصمت، حتى لا تتوزع البلاغات على مكانين
        raise SystemExit(f"\nلم يُفتح التطبيق. {exc.message_ar()}\n")
    print(f"حفظ البلاغات والصور: {desk.store.place_ar}")
    if not desk.config.has_key:
        print("\nمفتاح Gemini غير موجود. سيفتح التطبيق، لكن لن يعمل التحليل أو المحادثة قبل إضافته:\n" + SETUP_STEPS_AR + "\n")
    app = create_app(desk, public=public)
    print(links(base, setup_code), flush=True)
    # خلف الاستضافة يصل الطلب من خادمها، فنأخذ منه أن الزائر دخل عبر https
    uvicorn.run(app, host=host, port=port, log_level="warning", server_header=False, forwarded_allow_ips="*" if public else "127.0.0.1")


if __name__ == "__main__":
    main()
