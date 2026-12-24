import ast

from typethon.libraries.auth.digest_tables import tables
from typethon.libraries.auth.hashing import DIGEST, GZIP_LIVE, HASH_MODULES, expand_imports
from typethon.libraries.auth.hashing import NATIVES as DIGESTS
from typethon.libraries.auth.imports import lower_auth
from typethon.libraries.auth.jwt_prelude import JWT_TIME, JWT_WHOLE
from typethon.libraries.auth.jwt_prelude import NATIVES as TOKENS
from typethon.libraries.auth.password_prelude import ARGON2_HEADER, BCRYPT_HEADER
from typethon.libraries.auth.password_prelude import NATIVES as PASSWORDS
from typethon.libraries.auth.password_tables import blake_table, blowfish_table
from typethon.libraries.filesystem.library import GZIP
from typethon.libraries.json.forms import ANY
from typethon.middle.library import Expansion, Header, Library, Phase, Stage


def add_tokens(tree: ast.Module, expansion: Expansion) -> None:
    if lower_auth(tree, expansion.errors):
        expansion.needs.add(ANY)


LIBRARY = Library("auth", stages=(Stage(Phase.INCLUDED, add_tokens),))
LIBRARIES = (
    Library(
        "digest",
        DIGESTS,
        headers=(Header(DIGEST, before=lambda number: tables()),),
        rewritten=dict.fromkeys(HASH_MODULES, ()),
        stages=(Stage(Phase.INCLUDED, lambda tree, given: expand_imports(tree, given.errors)),),
    ),
    Library("gzip", headers=(Header(GZIP_LIVE, needs=(GZIP, "server/web.h"), late=True),)),
    Library(
        "passwords",
        PASSWORDS,
        headers=(
            Header(BCRYPT_HEADER, before=lambda number: [blowfish_table()]),
            Header(ARGON2_HEADER, before=lambda number: [blake_table()]),
        ),
    ),
    Library(
        "jwt",
        TOKENS,
        headers=(Header(JWT_WHOLE), Header(JWT_TIME, needs=("time/datetime.h",))),
        packages=("bcrypt", "jose", "jwt", "passlib.context", "pwdlib"),
    ),
)
