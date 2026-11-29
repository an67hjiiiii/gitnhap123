"""Đọc tệp tải lên có giới hạn dung lượng (29/11, WEB-UPL-05)."""
from __future__ import annotations

from fastapi import HTTPException, UploadFile


async def read_limited(file: UploadFile, limit: int, message: str) -> bytes:
    """Đọc theo khối 1 MB, dừng ngay khi vượt giới hạn (trước đây đọc cả tệp vào RAM rồi mới so)."""
    if file.size is not None and file.size > limit:
        raise HTTPException(413, message)
    chunks, total = [], 0
    while block := await file.read(1 << 20):
        total += len(block)
        if total > limit:
            raise HTTPException(413, message)
        chunks.append(block)
    return b"".join(chunks)
