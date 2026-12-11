"""Bounded reads of public-endpoint request bodies (issue #83).

The public ingest and heartbeat-ping endpoints authenticate with a token
carried in the URL, so their request bodies must never be buffered without
limit: a token holder — or anyone who guesses or leaks one — can otherwise
make the backend buffer an arbitrarily large (or endless, slow-trickling)
body per request, and the directly published backend port bypasses nginx's
``client_max_body_size`` mitigation on that path.

:func:`read_bounded_request_body` stream-reads the ASGI receive channel
under a hard byte cap and rejects with ``413`` as soon as the cap is
passed, so bytes past the cap are never buffered.
"""
from fastapi import HTTPException, Request, status


def _too_large(max_bytes: int) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_413_CONTENT_TOO_LARGE,
        detail=f"request body exceeds the {max_bytes}-byte limit",
    )


async def read_bounded_request_body(request: Request, *, max_bytes: int) -> bytes:
    """Stream-read the request body under a hard byte cap (issue #83).

    Returns the body bytes (at most *max_bytes*; the cap is inclusive — a
    body of exactly *max_bytes* bytes is read whole). A request whose
    declared ``Content-Length`` already exceeds the cap is rejected without
    reading any body; otherwise the receive channel is drained chunk by
    chunk and the read stops — with ``413`` — as soon as the cumulative
    size passes *max_bytes*. Chunked or misdeclared senders are caught by
    the streaming cap, which is the authoritative enforcement.
    """
    declared = request.headers.get("content-length")
    if declared is not None:
        try:
            oversized = int(declared) > max_bytes
        except ValueError:
            oversized = False  # Unparseable length: fall through to the stream.
        if oversized:
            raise _too_large(max_bytes)

    buf = bytearray()
    async for chunk in request.stream():
        if len(buf) + len(chunk) > max_bytes:
            raise _too_large(max_bytes)
        buf.extend(chunk)
    return bytes(buf)
