from collections.abc import Mapping
from functools import cache
from importlib.resources import files
from string import Template

RUNTIME = (
    "core/core.h",
    "core/exceptions.h",
    "core/memory.h",
    "objects/str.h",
    "core/hash.h",
    "core/index.h",
    "objects/str_methods.h",
    "core/arith.h",
    "core/math_funcs.h",
    "core/builtins.h",
    "objects/search.h",
    "objects/format.h",
    "objects/bytes.h",
    "system/file.h",
)
ASYNC = ("aio/tasks.h", "aio/pool.h", "aio/loop.h", "aio/coroutines.h", "aio/sockets.h")
SYNC = "aio/sync.h"
STREAMS = "aio/streams.h"
LISTEN = "aio/listen.h"
LOOP_SIGNALS = "aio/signals.h"
CHILDREN = "aio/children.h"
TEMPORAL_JSON = "json/datetime_json.h"
SYSTEM = ("system/system.h", "system/random.h")
EXTENSION = "core/extension.h"
UNICODE = "objects/unicode.h"
FS_HEADER = "system/fs.h"
PROCESS_HEADER = "system/process.h"
SIGNALS = "system/signals.h"
JSON = "json/json.h"
REGEX = "text/regex.h"
RE_MODULE = "text/re_module.h"
RE_RUN_TIME = "text/re_run_time.h"
REGEX_COMPILER = ("text/regex_parse.h", "text/regex_build.h")
VALIDATE = "json/validate.h"
MODELS = "json/models.h"
DETAILS = "json/details.h"
WEBURL = "server/weburl.h"
EMAIL = ("text/email.h", "text/email_check.h")
TEMPORAL = ("tt_N_date", "tt_N_time", "tt_N_IsoCalendarDate", "tt_N_ZoneInfo")
NATIVE = {
    "numbers/decimal.h": ("tt_Decimal",),
    "numbers/decimal_io.h": ("tt_Decimal",),
    "numbers/uuid.h": ("tt_UUID",),
    "time/zoneinfo.h": TEMPORAL,
    "time/datetime.h": TEMPORAL,
    "time/datetime_text.h": TEMPORAL,
}
DECIMAL_JSON = "json/decimal_json.h"
UUID_JSON = "json/uuid_json.h"
BYTES_JSON = "json/bytes_json.h"
TEMPLATES = ("objects/list.h", "objects/set.h")
HTTP = ("server/url.h", "server/http_request.h", "server/proxy.h", "server/http.h", "server/stream.h")
SQLITE = "system/sqlite.h"
WEB = ("server/form.h", "server/web.h", "server/websocket.h", "server/webstream.h", "server/sse.h", "server/web_main.h")
SEND = "server/send.h"
DIGEST = "crypto/digest.h"
GZIP = "system/gzip.h"
BCRYPT = "crypto/bcrypt.h"
ARGON2 = "crypto/argon2.h"
JWT_TIME = "crypto/jwt_time.h"
GZIP_STREAM = "system/gzip_stream.h"
NET = (
    "client/http_tls.h",
    "client/http_decode.h",
    "client/http_cookies.h",
    "client/http_client.h",
    "client/http_calls.h",
)
NET_ASYNC = "client/http_async.h"
HEADERS = (
    *RUNTIME,
    *SYSTEM,
    FS_HEADER,
    PROCESS_HEADER,
    SIGNALS,
    *ASYNC,
    SYNC,
    STREAMS,
    LISTEN,
    LOOP_SIGNALS,
    CHILDREN,
    TEMPORAL_JSON,
    EXTENSION,
    UNICODE,
    JSON,
    REGEX,
    VALIDATE,
    MODELS,
    DETAILS,
    RE_MODULE,
    RE_RUN_TIME,
    *REGEX_COMPILER,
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
