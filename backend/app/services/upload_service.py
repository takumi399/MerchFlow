"""Shared product image upload validation, storage, and data-URL loading helpers."""

from __future__ import annotations

import base64
import re
from pathlib import Path

from app.config import settings

MAX_IMAGE_BYTES = 5 * 1024 * 1024  # 5 MB per image
MAX_FILES_PER_REQUEST = 3
SAFE_FILENAME_RE = re.compile(r"^[a-f0-9]{32}\.(jpg|png|webp|gif)$")

EXT_TO_MIME: dict[str, str] = {
    ".jpg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".gif": "image/gif",
}


def detect_image_type(raw: bytes) -> tuple[str, str] | None:
    """Detect real image extension and MIME type from magic bytes."""
    if len(raw) < 12:
        return None
    if raw.startswith(b"\xff\xd8\xff"):
        return ".jpg", "image/jpeg"
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png", "image/png"
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return ".webp", "image/webp"
    if raw.startswith((b"GIF87a", b"GIF89a")):
        return ".gif", "image/gif"
    return None


def get_upload_dir() -> Path:
    """Resolve and ensure the configured upload directory exists."""
    root = Path(settings.upload_dir).resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def load_uploaded_images_as_data_urls(image_urls: list[str]) -> list[str]:
    """Read uploaded images from upload_dir and encode them as data URLs for vision calls."""
    upload_root = get_upload_dir()
    data_urls: list[str] = []
    for ref in image_urls[:MAX_FILES_PER_REQUEST]:
        if not ref.startswith("/api/v1/uploads/"):
            raise ValueError(f"Unsupported image reference: {ref}")
        filename = ref.rsplit("/", 1)[-1]
        if not SAFE_FILENAME_RE.match(filename):
            raise ValueError(f"Invalid uploaded filename: {filename}")
        target = (upload_root / filename).resolve()
        if target.parent != upload_root or not target.is_file():
            raise ValueError(f"Uploaded image not found: {filename}")
        ext = target.suffix.lower()
        mime = EXT_TO_MIME.get(ext, "image/jpeg")
        b64 = base64.b64encode(target.read_bytes()).decode("ascii")
        data_urls.append(f"data:{mime};base64,{b64}")
    return data_urls
