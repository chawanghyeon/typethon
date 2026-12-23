from typethon.libraries.asyncio.library import ASYNCIO
from typethon.libraries.auth.library import LIBRARIES as AUTH
from typethon.libraries.dataclasses.library import LIBRARY as DATACLASSES
from typethon.libraries.decimal.library import LIBRARY as DECIMAL
from typethon.libraries.fastapi.library import LIBRARY as FASTAPI
from typethon.libraries.filesystem.library import LIBRARY as FILESYSTEM
from typethon.libraries.http.library import LIBRARY as HTTP
from typethon.libraries.json.library import LIBRARY as JSON
from typethon.libraries.logging.library import LIBRARY as LOGGING
from typethon.libraries.math.library import LIBRARY as MATH
from typethon.libraries.os.library import LIBRARY as OS
from typethon.libraries.pathlib.library import LIBRARY as PATHLIB
from typethon.libraries.random.library import LIBRARY as RANDOM
from typethon.libraries.re.library import LIBRARY as RE
from typethon.libraries.signal.library import LIBRARY as SIGNAL
from typethon.libraries.sqlite3.library import SQLITE3
from typethon.libraries.sys.library import LIBRARY as SYS
from typethon.libraries.time.library import LIBRARY as TIME
from typethon.libraries.uuid.library import LIBRARY as UUID
from typethon.middle.library import Libraries, Library
from typethon.models.email_prelude import NATIVES as MAILBOXES
from typethon.models.source import NATIVES as PATTERNS
from typethon.models.url_prelude import NATIVES as ADDRESSES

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
        PATHLIB,
        SYS,
        TIME,
        LOGGING,
        RANDOM,
        SQLITE3,
        UUID,
        *AUTH,
        HTTP,
        Library("pydantic", {**ADDRESSES, **MAILBOXES, **PATTERNS}),
        RE,
        SIGNAL,
    )
)
