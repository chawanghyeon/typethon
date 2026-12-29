from typethon.libraries.anyio.library import LIBRARY as ANYIO
from typethon.libraries.argparse.library import LIBRARY as ARGPARSE
from typethon.libraries.ast.library import LIBRARY as AST
from typethon.libraries.asyncio.library import ASYNCIO
from typethon.libraries.atexit.library import LIBRARY as ATEXIT
from typethon.libraries.auth.library import LIBRARIES as DIGESTS
from typethon.libraries.auth.library import LIBRARY as AUTH
from typethon.libraries.bisect.library import LIBRARY as BISECT
from typethon.libraries.bytearray.library import LIBRARY as BYTEARRAY
from typethon.libraries.codecs.library import LIBRARY as CODECS
from typethon.libraries.collections.library import LIBRARY as COLLECTIONS
from typethon.libraries.collections_abc.library import LIBRARY as COLLECTIONS_ABC
from typethon.libraries.configparser.library import LIBRARY as CONFIGPARSER
from typethon.libraries.contextlib.library import LIBRARY as CONTEXTLIB
from typethon.libraries.contextvars.library import LIBRARY as CONTEXTVARS
from typethon.libraries.csv.library import LIBRARY as CSV
from typethon.libraries.dataclasses.library import LIBRARY as DATACLASSES
from typethon.libraries.datetime.library import DATETIME, ZONES
from typethon.libraries.decimal.library import LIBRARY as DECIMAL
from typethon.libraries.difflib.library import LIBRARY as DIFFLIB
from typethon.libraries.dotenv.library import LIBRARY as DOTENV
from typethon.libraries.email.library import LIBRARIES as EMAIL
from typethon.libraries.errno.library import LIBRARY as ERRNO
from typethon.libraries.fastapi.library import LIBRARY as FASTAPI
from typethon.libraries.filesystem.library import LIBRARY as FILESYSTEM
from typethon.libraries.fractions.library import LIBRARY as FRACTIONS
from typethon.libraries.functools.library import LIBRARY as FUNCTOOLS
from typethon.libraries.getpass.library import LIBRARY as GETPASS
from typethon.libraries.gzip.library import LIBRARY as GZIP
from typethon.libraries.heapq.library import LIBRARY as HEAPQ
from typethon.libraries.html.library import HTML, HTML_PARSER
from typethon.libraries.http.library import LIBRARY as HTTP
from typethon.libraries.http.names import HTTP as HTTP_NAMES
from typethon.libraries.http.names import HTTP_CLIENT
from typethon.libraries.http_server.library import LIBRARY as HTTP_SERVER
from typethon.libraries.importlib_metadata.library import LIBRARY as IMPORTLIB_METADATA
from typethon.libraries.inspect.library import LIBRARY as INSPECT
from typethon.libraries.io.library import LIBRARY as IO
from typethon.libraries.ipaddress.library import LIBRARY as IPADDRESS
from typethon.libraries.itertools.library import LIBRARY as ITERTOOLS
from typethon.libraries.json.library import LIBRARY as JSON
from typethon.libraries.locale.library import LIBRARY as LOCALE
from typethon.libraries.logging.library import LIBRARY as LOGGING
from typethon.libraries.math.library import LIBRARY as MATH
from typethon.libraries.mimetypes.library import LIBRARY as MIMETYPES
from typethon.libraries.operator.library import LIBRARY as OPERATOR
from typethon.libraries.os.library import LIBRARY as OS
from typethon.libraries.pathlib.library import LIBRARY as PATHLIB
from typethon.libraries.platform.library import LIBRARY as PLATFORM
from typethon.libraries.pprint.library import LIBRARY as PPRINT
from typethon.libraries.pydantic.library import LIBRARY as PYDANTIC
from typethon.libraries.pydantic_settings.library import LIBRARY as PYDANTIC_SETTINGS
from typethon.libraries.python_packages.library import LIBRARY as PYTHON_PACKAGES
from typethon.libraries.random.library import LIBRARY as RANDOM
from typethon.libraries.re.library import LIBRARY as RE
from typethon.libraries.shutil.library import LIBRARY as SHUTIL
from typethon.libraries.signal.library import LIBRARY as SIGNAL
from typethon.libraries.smtplib.library import LIBRARY as SMTPLIB
from typethon.libraries.socket.library import LIBRARY as SOCKET
from typethon.libraries.sqlite3.library import SQLITE3
from typethon.libraries.sqlmodel.library import LIBRARY as SQLMODEL
from typethon.libraries.ssl.library import LIBRARY as SSL
from typethon.libraries.struct.library import LIBRARY as STRUCT
from typethon.libraries.subprocess.library import LIBRARY as SUBPROCESS
from typethon.libraries.sys.library import LIBRARY as SYS
from typethon.libraries.tarfile.library import LIBRARY as TARFILE
from typethon.libraries.tempfile.library import LIBRARY as TEMPFILE
from typethon.libraries.time.library import LIBRARY as TIME
from typethon.libraries.tomllib.library import LIBRARY as TOMLLIB
from typethon.libraries.unicodedata.library import LIBRARY as UNICODEDATA
from typethon.libraries.urllib_parse.library import LIBRARY as URLLIB_PARSE
from typethon.libraries.urllib_robotparser.library import LIBRARY as URLLIB_ROBOTPARSER
from typethon.libraries.uuid.library import LIBRARY as UUID
from typethon.libraries.warnings.library import LIBRARY as WARNINGS
from typethon.libraries.xml.library import ELEMENT_TREE, SAXUTILS
from typethon.libraries.zipfile.library import LIBRARY as ZIPFILE
from typethon.middle.library import Libraries, Library, defined_in, internal_name, written_names


def source_only(*modules: str) -> tuple[Library, ...]:
    return tuple(Library(module, sources=defined_in(module)) for module in modules)


WHOLE = "`{name}` of ints gives an int in CPython where the answer is whole, and here it always gives a float"
STATISTICS = Library(
    "statistics",
    sources=defined_in("statistics"),
    gathers=tuple(internal_name("statistics", name) for name in written_names("statistics")),
    whole={
        internal_name("statistics", name): WHOLE.format(name=name)
        for name in ("mean", "median", "median_low", "median_high", "pvariance", "variance")
    },
)
LIBRARIES = Libraries(
    (
        JSON,
        DATACLASSES,
        ASYNCIO,
        PYDANTIC,
        PYDANTIC_SETTINGS,
        AUTH,
        FASTAPI,
        DECIMAL,
        FILESYSTEM,
        IO,
        MATH,
        SQLITE3,
        SQLMODEL,
        UUID,
        PYTHON_PACKAGES,
        DATETIME,
        ZONES,
        *DIGESTS,
        HTTP,
        RE,
        SIGNAL,
        OS,
        ERRNO,
        SYS,
        TIME,
        LOGGING,
        RANDOM,
        ARGPARSE,
        *source_only("string"),
        ITERTOOLS,
        BISECT,
        HEAPQ,
        OPERATOR,
        STATISTICS,
        FRACTIONS,
        COLLECTIONS,
        COLLECTIONS_ABC,
        *source_only("textwrap"),
        CSV,
        PATHLIB,
        TEMPFILE,
        SHUTIL,
        *source_only("calendar", "fnmatch", "glob", "zlib", "stat", "keyword"),
        PLATFORM,
        GETPASS,
        *source_only("shlex", "webbrowser"),
        SOCKET,
        SSL,
        *EMAIL,
        SMTPLIB,
        HTML,
        HTML_PARSER,
        HTTP_NAMES,
        HTTP_CLIENT,
        HTTP_SERVER,
        GZIP,
        ZIPFILE,
        TARFILE,
        ELEMENT_TREE,
        SAXUTILS,
        *source_only("binascii"),
        BYTEARRAY,
        CODECS,
        SUBPROCESS,
        TOMLLIB,
        AST,
        CONFIGPARSER,
        URLLIB_PARSE,
        URLLIB_ROBOTPARSER,
        MIMETYPES,
        IPADDRESS,
        UNICODEDATA,
        ATEXIT,
        CONTEXTVARS,
        WARNINGS,
        STRUCT,
        DIFFLIB,
        DOTENV,
        PPRINT,
        INSPECT,
        IMPORTLIB_METADATA,
        LOCALE,
        ANYIO,
        CONTEXTLIB,
        FUNCTOOLS,
    )
)
