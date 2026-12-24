import ast

from typethon.libraries.auth.digest_tables import digest_support, gzip_support
from typethon.libraries.auth.hashing import HASH_MODULES, expand_imports
from typethon.libraries.auth.hashing import NATIVES as DIGESTS
from typethon.libraries.auth.imports import lower_auth
from typethon.libraries.auth.jwt_prelude import NATIVES as TOKENS
from typethon.libraries.auth.password_prelude import NATIVES as PASSWORDS
from typethon.libraries.auth.password_tables import password_support, token_support
from typethon.libraries.json.forms import ANY
from typethon.middle.library import Expansion, Library, Phase, Stage


def add_tokens(tree: ast.Module, expansion: Expansion) -> None:
    if lower_auth(tree, expansion.errors):
        expansion.needs.add(ANY)


LIBRARY = Library("auth", stages=(Stage(Phase.INCLUDED, add_tokens),))
LIBRARIES = (
    Library(
        "digest",
        DIGESTS,
        support=digest_support,
        rewritten=dict.fromkeys(HASH_MODULES, ()),
        stages=(Stage(Phase.INCLUDED, lambda tree, given: expand_imports(tree, given.errors)),),
    ),
    Library("gzip", support=gzip_support),
    Library("passwords", PASSWORDS, support=password_support),
    Library("jwt", TOKENS, support=token_support, packages=("bcrypt", "jose", "jwt", "passlib.context", "pwdlib")),
)
