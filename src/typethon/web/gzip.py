DEFAULT_EXCLUDED = [
    "application/grpc",
    "application/gzip",
    "application/x-gzip",
    "application/zip",
    "audio/*",
    "font/woff",
    "font/woff2",
    "image/avif",
    "image/gif",
    "image/jpeg",
    "image/png",
    "image/webp",
    "text/event-stream",
    "video/*",
]

GZIP_PRELUDE = """
def ttw__status_of(response: WebResponse) -> int:
    code = response.status_code
    if code is None:
        return 200
    return code


def ttw__gzip_excluded(response: WebResponse, excluded: list[str]) -> bool:
    kind = response.headers.get_or("content-type", "")
    media = kind.split(";")[0].strip().lower()
    group = media.split("/")[0]
    if media in excluded or group + "/*" in excluded:
        return True
    return media.startswith("application/grpc+") and "application/grpc" in excluded


def ttw__gzip_open(request: WebRequest, response: inout[WebResponse], minimum: int, level: int) -> None:
    zipped = "gzip" in request.headers.get_or("accept-encoding", "")
    had = "vary" in response.headers
    ttw__native_gzip_live(request.handle, level, minimum, zipped, had, response.headers.get_or("vary", ""))
    ttw__vary(response, "Accept-Encoding")
    if zipped:
        response.headers["content-encoding"] = "gzip"
        del response.headers["content-length"]


def ttw__gzip_apply(
    request: WebRequest, response: inout[WebResponse], minimum: int, level: int, excluded: list[str]
) -> None:
    skipped = "content-encoding" in response.headers or ttw__status_of(response) == 206
    if skipped or ttw__gzip_excluded(response, excluded):
        return
    if response.live:
        ttw__gzip_open(request, response, minimum, level)
        return
    streamed = len(response.body) > 0 and "content-length" not in response.headers
    if len(response.body) < minimum and not streamed:
        return
    zipped = "gzip" in request.headers.get_or("accept-encoding", "")
    if zipped:
        packed: bytes = ttw__native_gzip(response.body, level, streamed)
        response.body = packed
    ttw__vary(response, "Accept-Encoding")
    if zipped:
        response.headers["content-encoding"] = "gzip"
        if not streamed:
            response.headers["content-length"] = str(len(response.body))
"""


def gzip_lines(head: str, following: str, minimum: int, level: int, excluded: list[str]) -> list[str]:
    return [
        head,
        f"    response = await {following}(request)",
        f"    ttw__gzip_apply(request, response, {minimum}, {level}, {excluded!r})",
        "    return response",
    ]
