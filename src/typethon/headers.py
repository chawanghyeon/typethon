from collections.abc import Mapping
from functools import cache
from importlib.resources import files
from string import Template

RUNTIME = (
    "core.h",
    "exceptions.h",
    "memory.h",
    "str.h",
    "hash.h",
    "index.h",
    "str_methods.h",
    "arith.h",
    "math_funcs.h",
    "builtins.h",
    "search.h",
    "format.h",
    "bytes.h",
    "file.h",
)
ASYNC = ("tasks.h", "pool.h", "loop.h", "coroutines.h")
SYNC = "sync.h"
TEMPORAL_JSON = "datetime_json.h"
SYSTEM = ("system.h", "random.h")
EXTENSION = "extension.h"
UNICODE = "unicode.h"
FS_HEADER = "fs.h"
PROCESS_HEADER = "process.h"
JSON = "json.h"
REGEX = "regex.h"
RE_MODULE = "re_module.h"
VALIDATE = "validate.h"
MODELS = "models.h"
WEBURL = "weburl.h"
EMAIL = ("email.h", "email_check.h")
TEMPORAL = ("tt_N_date", "tt_N_time", "tt_N_IsoCalendarDate", "tt_N_ZoneInfo")
NATIVE = {
    "decimal.h": ("tt_Decimal",),
    "decimal_io.h": ("tt_Decimal",),
    "uuid.h": ("tt_UUID",),
    "zoneinfo.h": TEMPORAL,
    "datetime.h": TEMPORAL,
    "datetime_text.h": TEMPORAL,
}
DECIMAL_JSON = "decimal_json.h"
UUID_JSON = "uuid_json.h"
BYTES_JSON = "bytes_json.h"
TEMPLATES = ("list.h", "set.h")
HTTP = ("url.h", "http_request.h", "http.h", "stream.h")
SQLITE = "sqlite.h"
WEB = ("form.h", "web.h", "websocket.h", "webstream.h", "sse.h")
SEND = "send.h"
DIGEST = "digest.h"
GZIP = "gzip.h"
BCRYPT = "bcrypt.h"
ARGON2 = "argon2.h"
JWT_TIME = "jwt_time.h"
GZIP_STREAM = "gzip_stream.h"
NET = ("http_tls.h", "http_decode.h", "http_client.h", "http_calls.h")
NET_ASYNC = "http_async.h"
HEADERS = (
    *RUNTIME,
    *SYSTEM,
    FS_HEADER,
    PROCESS_HEADER,
    *ASYNC,
    SYNC,
    TEMPORAL_JSON,
    EXTENSION,
    UNICODE,
    JSON,
    REGEX,
    VALIDATE,
    MODELS,
    RE_MODULE,
    WEBURL,
    *EMAIL,
    *NATIVE,
    DECIMAL_JSON,
    UUID_JSON,
    BYTES_JSON,
    *HTTP,
    *WEB,
    SEND,
    DIGEST,
    SQLITE,
    GZIP,
    BCRYPT,
    ARGON2,
    JWT_TIME,
    GZIP_STREAM,
    *NET,
    NET_ASYNC,
    *TEMPLATES,
)
SECTION = "//// "


def header(name: str) -> str:
    return files("typethon").joinpath("runtime", name).read_text()


def native_headers(text: str) -> list[str]:
    return [header(name) for name, markers in NATIVE.items() if any(marker in text for marker in markers)]


@cache
def sections(name: str) -> dict[str, Template]:
    parts = (part.partition("\n") for part in header(name).split(SECTION)[1:])
    return {title: Template(body) for title, _, body in parts}


def instantiate(name: str, section: str, values: Mapping[str, str]) -> list[str]:
    lines = [line for line in sections(name)[section].substitute(values).splitlines() if line.strip()]
    starts = [i for i, line in enumerate(lines) if line.startswith("static ")]
    return ["\n".join(lines[a:b]) for a, b in zip(starts, [*starts[1:], len(lines)], strict=True)]
