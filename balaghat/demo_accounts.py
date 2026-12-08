"""حسابان جاهزان للتجربة والعرض، مواطن ومدير: python -m balaghat.demo_accounts

كلمتا المرور تُولَّدان عشوائيًا وتُكتبان في storage/demo_accounts.txt على هذا الجهاز فقط، فلا تدخلان الكود ولا Git.
إعادة الأمر تعيّن كلمتين جديدتين للحسابين نفسيهما، ولا تمس أي حساب آخر.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

from .accounts import Accounts, Preferences, hash_password
from .store import StorageError
from .workflow import ComplaintDesk

# النطاق ‎.test‎ محجوز للتجارب، فلا يخص البريدان أحدًا
DEMO = (("citizen", "user@balaghat.test", "مواطن تجريبي"), ("admin", "admin@balaghat.test", "مدير تجريبي"))
FILE = "demo_accounts.txt"


def create(accounts: Accounts) -> dict[str, tuple[str, str]]:
    """ينشئ الحسابين، أو يعيد تفعيلهما بكلمتي مرور جديدتين. يعيد: الدور ← (البريد، كلمة المرور)."""
    store, made = accounts.store, {}
    for role, email, name in DEMO:
        password = accounts._temporary_password()
        user = store.user_by_email(email, citizen=role == "citizen")
        if user is None:
            store.add_user(email=email, name=name, role=role, password_hash=hash_password(password), prefs=Preferences().model_dump())
        else:
            store.update_user(user.id, role=role, active=True, password_hash=hash_password(password), must_change_password=False)
            store.end_sessions(uid=user.id)
        made[role] = (email, password)
    return made


def write(made: dict[str, tuple[str, str]], folder: Path) -> Path:
    base = f"http://127.0.0.1:{os.environ.get('BALAGHAT_PORT', '7860')}"
    parts = [f"{title}\nالرابط: {base}/{portal}\nالبريد: {made[role][0]}\nكلمة المرور: {made[role][1]}\n"
             for role, title, portal in (("citizen", "المواطن", "citizen"), ("admin", "المدير", "staff"))]
    path = folder / FILE
    path.touch(mode=0o600)
    path.chmod(0o600)
    path.write_text("حسابات التجربة. لا ترفع هذا الملف ولا ترسله.\n\n" + "\n".join(parts), encoding="utf-8")
    return path


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    try:
        desk = ComplaintDesk.from_env()
        path = write(create(desk.accounts), desk.storage)
    except StorageError as exc:
        print(exc.message_ar())
        return 1
    print(f"الحسابان جاهزان ({desk.store.place_ar}). بيانات الدخول في الملف: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
