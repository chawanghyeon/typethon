import ast

from typethon.libraries.auth.digest_tables import tables
from typethon.libraries.auth.hashing import BASE64_ERROR, BLAKE, DIGEST, GZIP_LIVE, HASH_MODULES, expand_imports
from typethon.libraries.auth.hashing import NATIVES as DIGESTS
from typethon.libraries.auth.imports import SHOWN, SOURCES, lower_auth, provided
from typethon.libraries.auth.jwt_prelude import JWT_TIME, JWT_WHOLE
from typethon.libraries.auth.jwt_prelude import NATIVES as TOKENS
from typethon.libraries.auth.password_prelude import ARGON2_HEADER, BCRYPT_HEADER
from typethon.libraries.auth.password_prelude import NATIVES as PASSWORDS
from typethon.libraries.auth.password_tables import blake_table, blowfish_table
from typethon.libraries.filesystem.library import GZIP
from typethon.libraries.json.forms import ANY
from typethon.middle.library import ErrorNumber, Expansion, Header, Library, Phase, Stage

BLAKE_CORE = "crypto/blake2.h"


def add_tokens(tree: ast.Module, expansion: Expansion) -> None:
    if lower_auth(tree, expansion.errors):
        expansion.needs.add(ANY)


def add_digests(tree: ast.Module, expansion: Expansion) -> None:
    expand_imports(tree, expansion.errors)
    expansion.called.add(BASE64_ERROR)


def base64_error(number: ErrorNumber) -> str:
    known = number(BASE64_ERROR)
    return f"#define TT_BASE64_ERROR {known if known.startswith('(') else 'TT_VALUE_ERROR'}"


LIBRARY = Library(
    "auth",
    writes=(
        *provided(SOURCES),
        *SHOWN,
        "PyJWTError",
        "JOSEError",
        "PwdlibError",
        "_base64_*",
        "_hashlib_*",
        "_hmac_*",
        "_secrets_*",
        "typethon_T",
    ),
    stages=(Stage(Phase.INCLUDED, add_tokens),),
)
LIBRARIES = (
    Library(
        "digest",
        DIGESTS,
        headers=(
            Header(DIGEST, before=lambda number: [base64_error(number), *tables()]),
            Header(BLAKE_CORE, before=lambda number: [blake_table()]),
            Header(BLAKE, needs=(DIGEST, BLAKE_CORE)),
        ),
        rewritten=dict.fromkeys(HASH_MODULES, ()),
        stages=(Stage(Phase.INCLUDED, add_digests),),
    ),
    Library("gzip", headers=(Header(GZIP_LIVE, needs=(GZIP, "server/web.h"), late=True),)),
    Library(
        "passwords",
        PASSWORDS,
        headers=(
            Header(BCRYPT_HEADER, before=lambda number: [blowfish_table()]),
            Header(ARGON2_HEADER, needs=(BLAKE_CORE,)),
        ),
    ),
    Library(
        "jwt",
        TOKENS,
        headers=(Header(JWT_WHOLE), Header(JWT_TIME, needs=("time/datetime.h",))),
        packages=("bcrypt", "jose", "jwt", "passlib.context", "pwdlib"),
    ),
)
