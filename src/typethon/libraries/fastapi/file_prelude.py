FILE_PRELUDE = """
class FileRanges:
    def __init__(self, starts: own[list[int]], ends: own[list[int]], status: int, text: str) -> None:
        self.starts: list[int] = starts
        self.ends: list[int] = ends
        self.status: int = status
        self.text: str = text


def ttw__file_stat(path: str) -> int:
    size = ttw__native_web_file_size(path)
    if size == -1:
        raise RuntimeError(f"File at path {path} does not exist.")
    if size < 0:
        raise RuntimeError(f"File at path {path} is not a file.")
    return size


def ttw__file_head(
    path: str,
    media_type: str | None,
    filename: str | None,
    disposition: str,
    headers: dict[str, str] | None,
    size: int,
) -> WebHeaders:
    head = WebHeaders()
    if headers is not None:
        for name, value in headers.items():
            head.append(name, value)
    named = path
    if filename is not None:
        if filename != "":
            named = filename
    guessed = ttw__native_web_mime_of(named)
    kind = "application/octet-stream"
    if media_type is not None:
        kind = media_type
    elif guessed != "":
        kind = guessed
    if "content-type" not in head:
        charset = kind.startswith("text/") and "charset=" not in kind.lower()
        head.append("content-type", kind + "; charset=utf-8" if charset else kind)
    if "accept-ranges" not in head:
        head.append("accept-ranges", "bytes")
    if filename is not None:
        quoted = ttw__native_web_quote_path(filename)
        shown = f'{disposition}; filename="{filename}"'
        if quoted != filename:
            shown = f"{disposition}; filename*=utf-8''{quoted}"
        if "content-disposition" not in head:
            head.append("content-disposition", shown)
    if "content-length" not in head:
        head.append("content-length", str(size))
    if "last-modified" not in head:
        head.append("last-modified", ttw__native_web_file_date(path))
    if "etag" not in head:
        head.append("etag", ttw__native_web_file_etag(path))
    return head


def ttw__file_made(head: WebHeaders, status: int, body: own[bytes]) -> WebResponse:
    made = WebResponse(body, status, None)
    for i in range(len(head)):
        made.headers.append(head.ttw__names[i], head.ttw__values[i])
    return made


def ttw__is_int(text: str) -> bool:
    digits = text
    if text.startswith("+") or text.startswith("-"):
        digits = text[1:]
    return digits != "" and digits.isascii() and digits.isdigit() and len(digits) < 19


def ttw__parse_ranges(text: str, size: int) -> FileRanges:
    found = FileRanges([], [], 0, "")
    for raw in text.split(","):
        part = raw.strip()
        if part == "" or part == "-" or "-" not in part:
            continue
        first, dash, last = part.partition("-")
        first = first.strip()
        last = last.strip()
        if (first != "" and not ttw__is_int(first)) or (last != "" and not ttw__is_int(last)):
            continue
        if first == "" and last == "":
            continue
        end = size
        if first == "":
            found.starts.append(max(size - int(last), 0))
        else:
            if last != "" and int(last) < size:
                end = int(last) + 1
            found.starts.append(int(first))
        found.ends.append(end)
    return found


def ttw__merged(found: FileRanges) -> FileRanges:
    starts: list[int] = []
    ends: list[int] = []
    for i in range(len(found.starts)):
        at = len(starts)
        while at > 0 and (
            starts[at - 1] > found.starts[i] or (starts[at - 1] == found.starts[i] and ends[at - 1] > found.ends[i])
        ):
            at -= 1
        starts.insert(at, found.starts[i])
        ends.insert(at, found.ends[i])
    out = FileRanges([starts[0]], [ends[0]], 0, "")
    for i in range(1, len(starts)):
        last = len(out.starts) - 1
        if starts[i] <= out.ends[last]:
            out.ends[last] = max(out.ends[last], ends[i])
        else:
            out.starts.append(starts[i])
            out.ends.append(ends[i])
    return out


def ttw__select(text: str, size: int) -> FileRanges:
    units, equals, spec = text.partition("=")
    if equals == "":
        return FileRanges([], [], 400, "Malformed range header.")
    if units.strip().lower() != "bytes":
        return FileRanges([], [], 400, "Only support bytes range")
    if spec.count(",") + 1 > 100:
        return FileRanges([], [], 0, "")
    found = ttw__parse_ranges(spec, size)
    if len(found.starts) == 0:
        return FileRanges([], [], 400, "Range header: range must be requested")
    for i in range(len(found.starts)):
        if found.starts[i] < 0 or found.starts[i] >= size:
            return FileRanges([], [], 416, "")
    for i in range(len(found.starts)):
        if found.starts[i] >= found.ends[i]:
            return FileRanges([], [], 400, "Range header: start must be less than end")
    if len(found.starts) == 1:
        return found
    return ttw__merged(found)


def ttw__fresh(if_range: str, head: WebHeaders) -> bool:
    if if_range.startswith("W/"):
        return False
    return if_range == head["last-modified"] or if_range == head["etag"]


def ttw__body(path: str, start: int, end: int, header_only: bool) -> bytes:
    if header_only:
        return b""
    return ttw__native_web_file_range(path, start, end)


def ttw__single(head: WebHeaders, path: str, chosen: FileRanges, size: int, header_only: bool) -> WebResponse:
    start = chosen.starts[0]
    end = chosen.ends[0]
    made = ttw__file_made(head, 206, ttw__body(path, start, end, header_only))
    made.headers["content-range"] = f"bytes {start}-{end - 1}/{size}"
    made.headers["content-length"] = str(end - start)
    return made


def ttw__multiple(head: WebHeaders, path: str, chosen: FileRanges, size: int, header_only: bool) -> WebResponse:
    boundary = ttw__native_web_random_hex(13)
    kind = head["content-type"]
    parts: list[bytes] = []
    total = 0
    for i in range(len(chosen.starts)):
        start = chosen.starts[i]
        end = chosen.ends[i]
        lead = f"--{boundary}\\r\\nContent-Type: {kind}\\r\\nContent-Range: bytes {start}-{end - 1}/{size}\\r\\n\\r\\n"
        encoded = lead.encode("latin-1")
        total += len(encoded) + (end - start) + 2
        parts.append(encoded)
        parts.append(ttw__body(path, start, end, header_only))
        parts.append(b"\\r\\n")
    tail = f"--{boundary}--".encode("latin-1")
    total += len(tail)
    parts.append(tail)
    made = ttw__file_made(head, 206, b"".join(parts))
    made.headers["content-type"] = f"multipart/byteranges; boundary={boundary}"
    made.headers["content-length"] = str(total)
    return made


def ttw__file_answer(request: WebRequest, head: WebHeaders, path: str, status: int, size: int) -> WebResponse:
    method = request.method.upper()
    given = request.headers
    asked = given.get("range")
    text = asked if asked is not None else ""
    simple = status != 200 or asked is None or (method != "GET" and method != "HEAD")
    if not simple:
        if_range = given.get("if-range")
        if if_range is not None:
            simple = not ttw__fresh(if_range, head)
    chosen = FileRanges([], [], 0, "")
    if not simple:
        chosen = ttw__select(text, size)
    if chosen.status == 400:
        return ttw__made_response(chosen.text.encode(), 400, "text/plain", None)
    if chosen.status == 416:
        return ttw__made_response(b"", 416, "text/plain", {"Content-Range": f"bytes */{size}"})
    if len(chosen.starts) == 0:
        return ttw__file_made(head, status, ttw__body(path, 0, size, method == "HEAD"))
    if len(chosen.starts) == 1:
        return ttw__single(head, path, chosen, size, method == "HEAD")
    return ttw__multiple(head, path, chosen, size, method == "HEAD")


def ttw__file_response(
    request: WebRequest,
    path: str,
    status_code: int,
    media_type: str | None,
    filename: str | None,
    disposition: str,
    headers: dict[str, str] | None,
) -> WebResponse:
    size = ttw__file_stat(path)
    head = ttw__file_head(path, media_type, filename, disposition, headers, size)
    return ttw__file_answer(request, head, path, status_code, size)


def ttw__not_modified(head: WebHeaders, given: WebHeaders) -> bool:
    matches = given.get("if-none-match")
    text = matches if matches is not None else ""
    if text != "":
        if text.strip() == "*":
            return True
        for tag in text.split(","):
            if tag.strip().removeprefix("W/") == head["etag"]:
                return True
        return False
    since = given.get("if-modified-since")
    if since is None:
        return False
    asked = ttw__native_web_http_seconds(since)
    changed = ttw__native_web_http_seconds(head["last-modified"])
    return asked >= 0 and changed >= 0 and asked >= changed


def ttw__static_status(request: WebRequest, path: str, size: int, status: int) -> WebResponse:
    head = ttw__file_head(path, None, None, "attachment", None, size)
    if ttw__not_modified(head, request.headers):
        made = ttw__made_response(b"", 304, None, None)
        made.headers.append("etag", head["etag"])
        return made
    return ttw__file_answer(request, head, path, status, size)


def ttw__static_file(request: WebRequest, path: str, size: int) -> WebResponse:
    return ttw__static_status(request, path, size, 200)


def ttw__static_size(path: str) -> int:
    if path == "":
        return -1
    return ttw__native_web_file_size(path)


def ttw__redirect_slash(request: WebRequest) -> WebResponse:
    url = request.url
    query = "?" + url.query if url.query != "" else ""
    target = f"{url.scheme}://{url.netloc}{url.path}/{query}"
    return ttw__redirect_response(ttw__native_web_quote_text(target), 307, None)


def ttw__static_page(
    request: WebRequest, directory: str, static_path: str, follow: bool, size: int
) -> WebResponse:
    if size == -2:
        index = ttw__native_web_static_lookup(directory, static_path + "/index.html", follow)
        found = ttw__static_size(index)
        if found >= 0:
            if not request.url.path.endswith("/"):
                return ttw__redirect_slash(request)
            return ttw__static_file(request, index, found)
    missing = ttw__native_web_static_lookup(directory, "404.html", follow)
    length = ttw__static_size(missing)
    if length >= 0:
        head = ttw__file_head(missing, None, None, "attachment", None, length)
        return ttw__file_answer(request, head, missing, 404, length)
    raise HTTPException(404, "null", None, True)


def ttw__static_response(
    request: WebRequest, directory: str, static_path: str, html: bool, follow: bool
) -> WebResponse:
    if request.method != "GET" and request.method != "HEAD":
        raise HTTPException(405, "null", {"Allow": "GET, HEAD"}, True)
    found = ttw__native_web_static_lookup(directory, static_path, follow)
    size = ttw__static_size(found)
    if size >= 0:
        return ttw__static_file(request, found, size)
    if html:
        return ttw__static_page(request, directory, static_path, follow, size)
    raise HTTPException(404, "null", None, True)


def ttw__frontend_file(directory: str, name: str) -> str:
    found = ttw__native_web_static_lookup(directory, name, False)
    if ttw__static_size(found) < 0:
        raise RuntimeError(f"Frontend fallback file '{name}' does not exist in directory '{directory}'.")
    return found


def ttw__frontend_check(directory: str, fallback: str) -> None:
    if ttw__native_web_file_size(directory) != -2:
        raise RuntimeError(f"Frontend directory '{directory}' does not exist.")
    if fallback == "index.html" or fallback == "404.html":
        ttw__frontend_file(directory, fallback)


def ttw__zero_quality(value: str) -> bool:
    text = value.strip()
    return text != "" and text.count(".") < 2 and text.replace(".", "").replace("0", "") == "" and "0" in text


def ttw__accepted(item: str) -> bool:
    pieces = item.split(";")
    media = pieces[0].strip().lower()
    if media != "text/html" and media != "application/xhtml+xml":
        return False
    for piece in pieces[1:]:
        name, equals, value = piece.partition("=")
        if equals != "" and name.strip().lower() == "q" and ttw__zero_quality(value):
            return False
    return True


def ttw__navigation(request: WebRequest) -> bool:
    given = request.headers.get("accept")
    text = given if given is not None else ""
    for item in text.split(","):
        if ttw__accepted(item):
            return True
    return False


def ttw__frontend_missing(request: WebRequest, directory: str, fallback: str) -> WebResponse:
    page = ttw__static_size(ttw__native_web_static_lookup(directory, "404.html", False))
    if fallback == "404.html" or (fallback == "auto" and page >= 0):
        return ttw__static_status(request, ttw__frontend_file(directory, "404.html"), page, 404)
    start = ttw__static_size(ttw__native_web_static_lookup(directory, "index.html", False))
    wanted = fallback == "index.html" or (fallback == "auto" and start >= 0)
    if wanted and ttw__navigation(request):
        return ttw__static_status(request, ttw__frontend_file(directory, "index.html"), start, 200)
    raise HTTPException(404, "null", None, True)


def ttw__frontend_response(request: WebRequest, directory: str, static_path: str, fallback: str) -> WebResponse:
    kind = ttw__native_web_file_size(directory)
    if kind == -1:
        raise RuntimeError(f"StaticFiles directory '{directory}' does not exist.")
    if kind != -2:
        raise RuntimeError(f"StaticFiles path '{directory}' is not a directory.")
    found = ttw__native_web_static_lookup(directory, static_path, False)
    size = ttw__static_size(found)
    index = ""
    shown = -1
    if size == -2:
        index = ttw__native_web_static_lookup(directory, static_path + "/index.html", False)
        shown = ttw__static_size(index)
    present = size >= 0 or shown >= 0
    if request.method != "GET" and request.method != "HEAD":
        raise HTTPException(405 if present else 404, "null", None, True)
    if size >= 0:
        return ttw__static_file(request, found, size)
    if shown >= 0:
        if not request.url.path.endswith("/"):
            return ttw__redirect_slash(request)
        return ttw__static_file(request, index, shown)
    return ttw__frontend_missing(request, directory, fallback)
"""
