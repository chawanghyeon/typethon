from typethon.libraries.asyncio.library import ASYNCIO
from typethon.libraries.auth.library import LIBRARIES as AUTH
from typethon.libraries.bisect.library import LIBRARY as BISECT
from typethon.libraries.collections.library import LIBRARY as COLLECTIONS
from typethon.libraries.configparser.library import LIBRARY as CONFIGPARSER
from typethon.libraries.dataclasses.library import LIBRARY as DATACLASSES
from typethon.libraries.datetime.library import DATETIME, ZONES
from typethon.libraries.decimal.library import LIBRARY as DECIMAL
from typethon.libraries.fastapi.library import LIBRARY as FASTAPI
from typethon.libraries.filesystem.library import LIBRARY as FILESYSTEM
from typethon.libraries.functools.library import LIBRARY as FUNCTOOLS
from typethon.libraries.gzip.library import LIBRARY as GZIP
from typethon.libraries.heapq.library import LIBRARY as HEAPQ
from typethon.libraries.http.library import LIBRARY as HTTP
from typethon.libraries.itertools.library import LIBRARY as ITERTOOLS
from typethon.libraries.json.library import LIBRARY as JSON
from typethon.libraries.logging.library import LIBRARY as LOGGING
from typethon.libraries.math.library import LIBRARY as MATH
from typethon.libraries.operator.library import LIBRARY as OPERATOR
from typethon.libraries.os.library import LIBRARY as OS
from typethon.libraries.pathlib.library import LIBRARY as PATHLIB
from typethon.libraries.pydantic.email_prelude import NATIVES as MAILBOXES
from typethon.libraries.pydantic.source import NATIVES as PATTERNS
from typethon.libraries.pydantic.url_prelude import NATIVES as ADDRESSES
from typethon.libraries.random.library import LIBRARY as RANDOM
from typethon.libraries.re.library import LIBRARY as RE
from typethon.libraries.signal.library import LIBRARY as SIGNAL
from typethon.libraries.sqlite3.library import SQLITE3
from typethon.libraries.subprocess.library import LIBRARY as SUBPROCESS
from typethon.libraries.sys.library import LIBRARY as SYS
from typethon.libraries.time.library import LIBRARY as TIME
from typethon.libraries.tomllib.library import LIBRARY as TOMLLIB
from typethon.libraries.urllib_parse.library import LIBRARY as URLLIB_PARSE
from typethon.libraries.uuid.library import LIBRARY as UUID
from typethon.middle.library import Libraries, Library, defined_in


def source_only(*modules: str) -> tuple[Library, ...]:
    return tuple(Library(module, sources=defined_in(module)) for module in modules)


LIBRARIES = Libraries(
    (
        FASTAPI,
        ASYNCIO,
        JSON,
        DATACLASSES,
        DECIMAL,
        FILESYSTEM,
        MATH,
        OS,
        SYS,
        TIME,
        LOGGING,
        RANDOM,
        SQLITE3,
        UUID,
        DATETIME,
        ZONES,
        *AUTH,
        HTTP,
        Library("pydantic", {**ADDRESSES, **MAILBOXES, **PATTERNS}),
        RE,
        SIGNAL,
        *source_only("string"),
        ITERTOOLS,
        BISECT,
        HEAPQ,
        OPERATOR,
        FUNCTOOLS,
        *source_only("statistics"),
        COLLECTIONS,
        *source_only("textwrap"),
        PATHLIB,
        *source_only("csv", "tempfile", "shutil", "calendar", "io", "fnmatch", "glob", "getpass", "platform", "zlib"),
        GZIP,
        SUBPROCESS,
        TOMLLIB,
        CONFIGPARSER,
        URLLIB_PARSE,
    )
)
