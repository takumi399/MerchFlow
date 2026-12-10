"""Product image upload and safe serving endpoints."""

from __future__ import annotations

import asyncio
from pathlib import Path
import uuid

from fastapi import APIRouter, File, HTTPException, UploadFile, status
from fastapi.responses import FileResponse

from app.schemas.dto import UploadedImageDTO
from app.services.upload_service import (
    EXT_TO_MIME,
    MAX_FILES_PER_REQUEST,
    MAX_IMAGE_BYTES,
    SAFE_FILENAME_RE,
    detect_image_type,
    get_upload_dir,
)

router = APIRouter(prefix="/uploads", tags=["uploads"])

_CHUNK_BYTES = 64 * 1024


async def _read_bounded_upload(up: UploadFile, max_bytes: int) -> bytes:
    """Read an UploadFile in chunks, aborting as soon as it exceeds max_bytes."""
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await up.read(_CHUNK_BYTES)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"图片 {up.filename or ''} 超过 5MB 大小限制",
            )
        chunks.append(chunk)
    return b"".join(chunks)


@router.post("/images", response_model=list[UploadedImageDTO], status_code=status.HTTP_201_CREATED)
async def upload_images(files: list[UploadFile] = File(...)) -> list[UploadedImageDTO]:
    """Upload 1 to 3 product images (JPG/PNG/WebP/GIF, max 5MB each)."""
    if not files:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="请至少上传 1 张商品图片",
        )
    if len(files) > MAX_FILES_PER_REQUEST:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"单次最多上传 {MAX_FILES_PER_REQUEST} 张图片",
        )

    # Validate all files in memory (bounded <= 5MB each) before writing anything to disk.
    prepared: list[tuple[str, str, str, bytes]] = []
    try:
        for up in files:
            raw = await _read_bounded_upload(up, MAX_IMAGE_BYTES)
            detected = detect_image_type(raw)
            if detected is None:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="仅支持 JPG、PNG、WebP 或 GIF 格式的有效图片文件",
                )
            ext, mime = detected
            file_id = uuid.uuid4().hex
            safe_name = f"{file_id}{ext}"
            prepared.append((file_id, safe_name, mime, raw))
    finally:
        for up in files:
            await up.close()

    upload_root = get_upload_dir()
    written_paths: list[Path] = []
    results: list[UploadedImageDTO] = []

    try:
        for file_id, safe_name, mime, raw in prepared:
            dest = upload_root / safe_name
            await asyncio.to_thread(dest.write_bytes, raw)
            written_paths.append(dest)
            results.append(
                UploadedImageDTO(
                    id=file_id,
                    filename=safe_name,
                    url=f"/api/v1/uploads/{safe_name}",
                    mime_type=mime,
                    size_bytes=len(raw),
                )
            )
    except Exception:
        for path in written_paths:
            path.unlink(missing_ok=True)
        raise

    return results


@router.get("/{filename}")
async def get_uploaded_image(filename: str) -> FileResponse:
    """Serve an uploaded product image safely by validated hex filename."""
    if not SAFE_FILENAME_RE.match(filename):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Image not found",
        )
    upload_root = get_upload_dir()
    target = (upload_root / filename).resolve()
    if target.parent != upload_root or not target.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Image not found",
        )
    mime = EXT_TO_MIME.get(target.suffix.lower(), "application/octet-stream")
    return FileResponse(path=str(target), media_type=mime)
