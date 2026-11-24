"""Streaming-safe upload helpers."""
from fastapi import HTTPException, UploadFile, status

from app.schemas.common import ErrorCode, ErrorDetail


async def read_upload_limited(
    upload: UploadFile,
    max_bytes: int,
    *,
    field_name: str = "file",
) -> bytes:
    """Read at most ``max_bytes`` and reject oversized uploads immediately.

    Starlette spools uploads to disk, so this avoids loading an unbounded file
    into memory before the old post-read size check runs.
    """
    data = await upload.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=ErrorDetail(
                code=ErrorCode.INVALID_REQUEST,
                message=f"{field_name} is larger than the {max_bytes // (1024 * 1024)} MB limit",
                recoverable=True,
                suggestions=["Upload a smaller PDF or paste the text instead"],
            ).model_dump(),
        )
    return data
