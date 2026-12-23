from typethon.libraries.auth.digest_tables import digest_support, gzip_support
from typethon.libraries.auth.hashing import NATIVES as DIGESTS
from typethon.libraries.auth.jwt_prelude import NATIVES as TOKENS
from typethon.libraries.auth.password_prelude import NATIVES as PASSWORDS
from typethon.libraries.auth.password_tables import password_support, token_support
from typethon.middle.library import Library

LIBRARIES = (
    Library("digest", DIGESTS, support=digest_support),
    Library("gzip", support=gzip_support),
    Library("passwords", PASSWORDS, support=password_support),
    Library("jwt", TOKENS, support=token_support),
)
