import re

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import FILE_START, CompileError, error_in, help_only

PORTS = {"http": 80, "https": 443, "ws": 80, "wss": 443, "ftp": 21}
FRAGMENT = ' "<>`'
QUERY = ' "#<>'
PATH = ' "<>`#?{}'
CONTROLS = "".join(map(chr, range(0x21)))
URL = re.compile(r"([a-z][a-z0-9+.\-]*):([^?#]*)(?:\?([^#]*))?(?:#(.*))?", re.DOTALL | re.IGNORECASE)
AUTHORITY = re.compile(r"[/\\]*([a-z0-9_~!$&'()*+,;=.\-]+)(?::([0-9]*))?((?:[/\\].*)?)", re.DOTALL | re.IGNORECASE)
NUMBER = re.compile(r"[0-9]+|0x[0-9a-f]*")
ADDRESS = re.compile(r"(?:(?:25[0-5]|2[0-4][0-9]|1[0-9][0-9]|[1-9]?[0-9])(?:\.(?!$)|$)){4}")
ATOM = r"[A-Za-z0-9!#$%&'*+/=?^_`{|}~\-]+"
LABEL = r"(?!..--)[A-Za-z0-9](?:[A-Za-z0-9\-]{0,61}[A-Za-z0-9])?"
EMAIL = re.compile(rf"(?=.{{1,254}}$)((?=.{{1,64}}@){ATOM}(?:\.{ATOM})*)@((?:{LABEL}\.)+{LABEL}(?<=[A-Za-z]))")
RESERVED = ("arpa", "invalid", "local", "localhost", "onion", "test")


def refused(text: str, kind: str, form: str) -> CompileError:
    message = f"`{text}` is given to the OpenAPI document as {kind}, which typethon normalizes only when it is {form}"
    return error_in(FILE_START, Code.UNSUPPORTED_SYNTAX, message, (), help_only("write it in that form"))


def percent_encoded(text: str, reserved: str) -> str:
    kept = (chr(b) if 0x20 <= b <= 0x7E and chr(b) not in reserved else f"%{b:02X}" for b in text.encode())
    return "".join(kept)


def resolved_path(path: str) -> str:
    out: list[str] = []
    parts = re.split(r"[/\\]", path[1:])
    for i, part in enumerate(parts):
        name = part.lower().replace("%2e", ".")
        if name == "..":
            out = out[:-1]
        if name not in (".", ".."):
            out.append(percent_encoded(part, PATH))
        elif i + 1 == len(parts):
            out.append("")
    return "/" + "/".join(out)


def web_address(scheme: str, rest: str) -> str | None:
    found = AUTHORITY.fullmatch(rest)
    if found is None:
        return None
    host, port, path = found[1].lower(), found[2], found[3]
    if NUMBER.fullmatch(host.removesuffix(".").rpartition(".")[2]) and not ADDRESS.fullmatch(host):
        return None
    if port and int(port) > 65535:
        return None
    shown = f":{int(port)}" if port and int(port) != PORTS[scheme] else ""
    return f"//{host}{shown}{resolved_path(path)}"


def normal_url(value: object) -> object:
    if not isinstance(value, str):
        return value
    text = re.sub(r"[\t\r\n]", "", value.strip(CONTROLS))
    found = URL.fullmatch(text)
    scheme = "" if found is None else found[1].lower()
    special = scheme in PORTS
    body = None
    if found is not None and special:
        body = web_address(scheme, found[2])
    elif found is not None and scheme == "mailto" and not found[2].startswith("/"):
        body = percent_encoded(found[2], "")
    if found is None or body is None:
        raise refused(value, "a URL", "an `http`, `https`, `ws`, `wss` or `ftp` URL of an ASCII host, or `mailto:`")
    query = "" if found[3] is None else "?" + percent_encoded(found[3], QUERY + "'" * special)
    fragment = "" if found[4] is None else "#" + percent_encoded(found[4].replace("\0", ""), FRAGMENT)
    return f"{scheme}:{body}{query}{fragment}"


def normal_email(value: object) -> object:
    if not isinstance(value, str):
        return value
    found = EMAIL.fullmatch(value)
    if found is None or found[2].lower().rpartition(".")[2] in RESERVED:
        raise refused(value, "an email address", "`name@domain` in ASCII with a domain that is not reserved")
    return f"{found[1]}@{found[2].lower()}"
