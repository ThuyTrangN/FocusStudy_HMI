"""Bounded FileResponse; delay headers until opening/first read succeeds."""
from starlette.responses import FileResponse, JSONResponse
from ...core.errors import error_body


class OwnedPdfResponse(FileResponse):
    def __init__(self, path, *, filename, stat_result):
        super().__init__(path, filename=filename, stat_result=stat_result,
                         media_type="application/pdf", content_disposition_type="inline",
                         headers={"Cache-Control": "private, no-store",
                                  "X-Content-Type-Options": "nosniff"})

    async def __call__(self, scope, receive, send):
        start = None
        started = False

        async def delayed(message):
            nonlocal start, started
            if message["type"] == "http.response.start":
                start = message
                headers = dict(message["headers"])
                # Starlette 0.46.2 omits the unit in its 416 Content-Range.
                if message["status"] == 416 and headers.get(b"content-range", b"").startswith(b"*/"):
                    headers[b"content-range"] = b"bytes " + headers[b"content-range"]
                headers[b"cache-control"] = b"private, no-store"
                headers[b"x-content-type-options"] = b"nosniff"
                start["headers"] = list(headers.items())
                return
            if not started:
                await send(start)
                started = True
            await send(message)

        try:
            await super().__call__(scope, receive, delayed)
        except OSError:
            if started:
                # Streaming already started: HTTP status can no longer change.
                raise
            response = JSONResponse(error_body("DOCUMENT_FILE_UNAVAILABLE",
                "File tài liệu hiện không đọc được. Hãy tải lại.", {},
                scope.get("state", {}).get("request_id", "")), status_code=503,
                headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})
            await response(scope, receive, send)
