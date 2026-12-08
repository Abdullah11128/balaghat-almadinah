"""تجهيز الصور: تحقق، تصغير، إزالة بيانات EXIF (ومنها الموقع)، وبصمة للمقارنة."""
from __future__ import annotations

import hashlib
import io
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from .errors import ImageError

MAX_BYTES = 15 * 1024 * 1024
MAX_PIXELS = 60_000_000
MAX_SIDE = 1536
MIN_SIDE = 32
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP", "MPO", "BMP", "GIF"}


@dataclass(frozen=True)
class PreparedImage:
    data: bytes
    width: int
    height: int
    sha256: str
    dhash: str
    mime_type: str = "image/jpeg"


def _dhash(img: Image.Image) -> str:
    """بصمة فرق 64 بت: تتشابه للصور المتشابهة حتى لو تغيّر الحجم أو الضغط."""
    g = np.asarray(img.convert("L").resize((9, 8), Image.Resampling.LANCZOS), dtype=np.int16)
    bits = (g[:, 1:] > g[:, :-1]).flatten()
    return f"{int(''.join('1' if b else '0' for b in bits), 2):016x}"


def image_similarity(a: str | None, b: str | None) -> float | None:
    """1 = متطابقتان بصريًا. None إذا كانت إحدى الصورتين غير موجودة."""
    if not a or not b:
        return None
    return 1 - (int(a, 16) ^ int(b, 16)).bit_count() / 64


def prepare_image(source: str | Path | bytes | Image.Image) -> PreparedImage:
    try:
        if isinstance(source, Image.Image):
            img = source
        else:
            raw = source if isinstance(source, bytes) else Path(source).read_bytes()
            if len(raw) > MAX_BYTES:
                raise ImageError(f"حجم الصورة أكبر من {MAX_BYTES // (1024 * 1024)} ميجابايت. صغّرها ثم أعد رفعها.")
            img = Image.open(io.BytesIO(raw))
            if img.format not in ALLOWED_FORMATS:
                raise ImageError("صيغة الصورة غير مدعومة. استخدم JPG أو PNG أو WEBP.")
        if img.width * img.height > MAX_PIXELS:
            raise ImageError("أبعاد الصورة كبيرة جدًا. صغّرها ثم أعد رفعها.")
        if min(img.size) < MIN_SIDE:
            raise ImageError("الصورة صغيرة جدًا ولا يمكن تحليلها.")
        img = ImageOps.exif_transpose(img)
        if img.mode in ("RGBA", "LA", "P"):
            img = img.convert("RGBA")
            flat = Image.new("RGB", img.size, "white")
            flat.paste(img, mask=img.getchannel("A"))
            img = flat
        img = img.convert("RGB")
        img.thumbnail((MAX_SIDE, MAX_SIDE), Image.Resampling.LANCZOS)
    except ImageError:
        raise
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
        raise ImageError("تعذّر فتح الصورة. قد يكون الملف تالفًا أو ليس صورة.") from exc
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=86, optimize=True)   # ملف جديد بلا EXIF
    data = buf.getvalue()
    return PreparedImage(data=data, width=img.width, height=img.height,
                         sha256=hashlib.sha256(data).hexdigest(), dhash=_dhash(img))
