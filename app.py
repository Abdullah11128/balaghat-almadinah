"""نقطة تشغيل «بلاغات المدينة»: python app.py

التشغيل محلي فقط على 127.0.0.1 ومن دون رابط مشاركة عام.
مشروع تعليمي، وليس أداة حقيقية لقرارات الطوارئ.
"""
from __future__ import annotations

import logging
import os
import sys

import uvicorn

from balaghat.ai.errors import SETUP_STEPS_AR
from balaghat.store import StorageError
from balaghat.web import create_app
from balaghat.workflow import ComplaintDesk

HOST, PORT = "127.0.0.1", int(os.environ.get("BALAGHAT_PORT", "7860"))


def links(setup_code: str) -> str:
    base = f"http://{HOST}:{PORT}"
    out = f"\nبوابة المواطن:  {base}/citizen\nبوابة الموظف:  {base}/staff\n"
    if setup_code:
        out += f"\nلا يوجد مدير بعد. أنشئ حسابه من هذا الرابط، ولا ترسله لأحد:\n{base}/staff/setup?code={setup_code}\n"
    return out + "\nلإيقاف التطبيق اضغط Ctrl+C\n"


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")       # حتى تظهر العربية في نافذة Windows
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    try:
        desk = ComplaintDesk.from_env()
        setup_code = desk.accounts.setup_code
    except StorageError as exc:      # لا نرجع للحفظ المحلي بصمت، حتى لا تتوزع البلاغات على مكانين
        raise SystemExit(f"\nلم يُفتح التطبيق. {exc.message_ar()}\n")
    print(f"حفظ البلاغات والصور: {desk.store.place_ar}")
    if not desk.config.has_key:
        print("\nمفتاح Gemini غير موجود. سيفتح التطبيق، لكن لن يعمل التحليل أو المحادثة قبل إضافته:\n" + SETUP_STEPS_AR + "\n")
    app = create_app(desk)
    print(links(setup_code), flush=True)
    uvicorn.run(app, host=HOST, port=PORT, log_level="warning", server_header=False)


if __name__ == "__main__":
    main()
