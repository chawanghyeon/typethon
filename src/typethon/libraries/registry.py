from typethon.libraries.asyncio.library import ASYNCIO
from typethon.libraries.decimal.library import LIBRARY as DECIMAL
from typethon.libraries.sqlite3.library import SQLITE3
from typethon.libraries.uuid.library import LIBRARY as UUID
from typethon.middle.library import Libraries, Library
from typethon.models.email_prelude import NATIVES as MAILBOXES
from typethon.models.source import NATIVES as PATTERNS
from typethon.models.url_prelude import NATIVES as ADDRESSES
from typethon.stdlib.auth.hashing import NATIVES as DIGESTS
from typethon.stdlib.auth.jwt_prelude import NATIVES as TOKENS
from typethon.stdlib.auth.password_prelude import NATIVES as PASSWORDS
from typethon.stdlib.http.prelude import NATIVES as NETWORK
from typethon.stdlib.re.prelude import NATIVES as MATCHING
from typethon.stdlib.signals import NATIVES as SIGNALLING

LIBRARIES = Libraries(
    (
        ASYNCIO,
        DECIMAL,
        SQLITE3,
        UUID,
        Library("digest", DIGESTS),
        Library("http_client", NETWORK),
        Library("jwt", TOKENS),
        Library("passwords", PASSWORDS),
        Library("pydantic", {**ADDRESSES, **MAILBOXES, **PATTERNS}),
        Library("re", MATCHING),
        Library("signal", SIGNALLING),
    )
)
