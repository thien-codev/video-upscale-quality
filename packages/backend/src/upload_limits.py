"""Reject oversized uploads while they are still arriving (issue #19).

An ASGI middleware for the multipart job routes: a Content-Length over the limit is
refused with 413 before a single body byte is read, and a body without Content-Length
(chunked transfer) is cut off with 413 as soon as it passes the limit. Nothing is
buffered here; the multipart parser spools to disk, so memory stays bounded.
"""

from __future__ import annotations

from .config import get_settings
from .errors import ApiError, error_response

MULTIPART_PATHS = {"/api/v1/jobs": 1, "/api/v1/jobs/batch": 10}  # path -> files allowed per request
OVERHEAD_BYTES = 1024 * 1024  # form fields and multipart boundaries


class UploadSizeLimitMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] != "POST" or scope["path"].rstrip("/") not in MULTIPART_PATHS:
            await self.app(scope, receive, send)
            return

        settings = get_settings()
        files = MULTIPART_PATHS[scope["path"].rstrip("/")]
        limit = settings.max_file_size_mb * 1024 * 1024 * files + OVERHEAD_BYTES

        headers = {k: v for k, v in scope["headers"]}
        declared = headers.get(b"content-length")
        if declared is not None:
            try:
                too_big = int(declared) > limit
            except ValueError:
                too_big = False
            if too_big:
                response = error_response(
                    413, "file_too_large",
                    f"The upload is larger than the {settings.max_file_size_mb} MB limit",
                    {"max_mb": settings.max_file_size_mb}, headers={"Connection": "close"})
                await response(scope, receive, send)
                return

        received = 0

        async def limited_receive():
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    raise ApiError(413, "file_too_large",
                                   f"The upload is larger than the {settings.max_file_size_mb} MB limit",
                                   max_mb=settings.max_file_size_mb)
            return message

        await self.app(scope, limited_receive, send)
