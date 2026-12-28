import ast
from collections.abc import Mapping
from functools import cache

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, Diagnostics, error_at
from typethon.libraries.filesystem.library import GZIP
from typethon.middle.library import internal_name
from typethon.middle.limits import AS_INT, MOST, Limit, Limited
from typethon.middle.natives import Native, Natives, built, native
from typethon.middle.types import BOOL, BYTES, INT, INT_MIN, NONE, STR
from typethon.middle.version import PYTHON
from typethon.syntax.astutil import anchor_of, placed
from typethon.syntax.declarations import defines
from typethon.syntax.expressions import string_literal
from typethon.syntax.imports import imports_by_name, loads_from
from typethon.syntax.new_nodes import loaded
from typethon.syntax.statements import after_imports
from typethon.syntax.walk import Transformer, check_items, visit_items

HASH_MODULES = ("hashlib", "hmac", "secrets", "base64")
ALGORITHMS = {
    "md5": (16, 64),
    "sha1": (20, 64),
    "sha224": (28, 64),
    "sha256": (32, 64),
    "sha384": (48, 128),
    "sha512": (64, 128),
}
BLAKES = {"blake2b": (64, 128, 16), "blake2s": (32, 64, 8)}
HASH_CLASSES = ("HASH", "BLAKE2")
DIGEST_SIZE_NAMED = 314
GENERIC = ("hmac", "secrets", "base64")
CALL = "ttw__native_"

BASE64_ERROR = internal_name("binascii", "Error")
DIGEST, BLAKE, GZIP_LIVE = "crypto/digest.h", "crypto/blake2_hash.h", "system/gzip_stream.h"
MANY_ROUNDS, LONG_KEY = "iteration value is too great.", "key length is too great."
ROUNDS = Limited(INT, Limit("int64_t", INT_MIN, MOST, MANY_ROUNDS, MANY_ROUNDS))
LENGTH = Limited(INT, Limit("int64_t", INT_MIN, MOST, LONG_KEY, LONG_KEY))
NATIVES: Natives = {
    "hash": (Native((STR, BYTES), BYTES, "tt_digest_hash", (DIGEST,)),),
    "blake2": (Native((STR, INT, BYTES, BYTES, BYTES, BYTES), BYTES, "tt_blake2_hash", (BLAKE,)),),
    "digest_name": (Native((STR,), STR, "tt_digest_name", (DIGEST,)),),
    "size": (Native((STR,), INT, "tt_digest_size", (DIGEST,)),),
    "block": (Native((STR,), INT, "tt_digest_block", (DIGEST,)),),
    "hmac": (Native((STR, BYTES, BYTES), BYTES, "tt_digest_hmac", (DIGEST,)),),
    "pbkdf2": (native((STR, BYTES, BYTES, ROUNDS, LENGTH, BOOL), BYTES, "tt_digest_pbkdf2", (DIGEST,)),),
    "equal": (
        Native((STR, STR), BOOL, "tt_digest_equal_text", (DIGEST,)),
        Native((BYTES, BYTES), BOOL, "tt_digest_equal_bytes", (DIGEST,)),
    ),
    "random_bytes": (Native((INT,), BYTES, "tt_random_bytes"),),
    "random_below": (Native((INT,), INT, "tt_digest_random_below", (DIGEST,)),),
    "now": (Native((), INT, "tt_digest_now", (DIGEST,)),),
    "gzip": (native((BYTES, AS_INT, BOOL), BYTES, "tt_gzip_compress", (GZIP,)),),
    "gzip_live": (native((INT, AS_INT, INT, BOOL, BOOL, STR), NONE, "tt_gzip_live", (GZIP_LIVE,)),),
    "b64_encode": (Native((BYTES, BYTES), BYTES, "tt_digest_b64_encode", (DIGEST,)),),
    "b64_decode": (
        Native((STR, BYTES, BOOL), BYTES, "tt_digest_b64_decode_text", (DIGEST,)),
        Native((BYTES, BYTES, BOOL), BYTES, "tt_digest_b64_decode_bytes", (DIGEST,)),
    ),
    "unhex": (
        Native((STR, BOOL), BYTES, "tt_digest_unhex_text", (DIGEST,)),
        Native((BYTES, BOOL), BYTES, "tt_digest_unhex_bytes", (DIGEST,)),
    ),
}

IMPORTS = {
    "TypeVar": "from typing import TypeVar",
    "Self": "from typing import Self",
    "inout": "from typethon import inout",
}
COMMON = 'typethon_T = TypeVar("typethon_T")'

SIZES = """    @property
    def name(self) -> str:
        return self.ttw__name

    @property
    def digest_size(self) -> int:
        return self.ttw__digest_size

    @property
    def block_size(self) -> int:
        return self.ttw__block_size
"""

HASH_CLASS = f"""
class _hashlib_HASH:
    def __init__(self, name: str, digest_size: int, block_size: int, data: bytes) -> None:
        self.ttw__name: str = name
        self.ttw__digest_size: int = digest_size
        self.ttw__block_size: int = block_size
        self.ttw__data: bytes = data

{SIZES}
    def update(self: inout[Self], data: bytes) -> None:
        self.ttw__data += data

    def copy(self) -> Self:
        return _hashlib_HASH(self.ttw__name, self.ttw__digest_size, self.ttw__block_size, self.ttw__data)

    def digest(self) -> bytes:
        return ttw__native_hash(self.ttw__name, self.ttw__data)

    def hexdigest(self) -> str:
        return self.digest().hex()
"""

BLAKE_CLASS = f"""
class _hashlib_BLAKE2:
    def __init__(
        self, name: str, digest_size: int, block_size: int, key: bytes, salt: bytes, person: bytes, data: bytes
    ) -> None:
        self.ttw__name: str = name
        self.ttw__digest_size: int = digest_size
        self.ttw__block_size: int = block_size
        self.ttw__key: bytes = key
        self.ttw__salt: bytes = salt
        self.ttw__person: bytes = person
        self.ttw__data: bytes = data

{SIZES}
    def update(self: inout[Self], data: bytes) -> None:
        self.ttw__data += data

    def copy(self) -> Self:
        name, size, block, key = self.ttw__name, self.ttw__digest_size, self.ttw__block_size, self.ttw__key
        return _hashlib_BLAKE2(name, size, block, key, self.ttw__salt, self.ttw__person, self.ttw__data)

    def digest(self) -> bytes:
        size, key, salt = self.ttw__digest_size, self.ttw__key, self.ttw__salt
        return ttw__native_blake2(self.ttw__name, size, key, salt, self.ttw__person, self.ttw__data)

    def hexdigest(self) -> str:
        return self.digest().hex()
"""

HASH_FUNCTIONS = """
def _hashlib_new(name: str, data: bytes = b"", usedforsecurity: bool = True) -> _hashlib_HASH:
    return _hashlib_HASH(ttw__native_digest_name(name), ttw__native_size(name), ttw__native_block(name), data)


def _hashlib_pbkdf2_hmac(
    hash_name: str, password: bytes, salt: bytes, iterations: int, dklen: int | None = None
) -> bytes:
    if dklen is None:
        return ttw__native_pbkdf2(hash_name, password, salt, iterations, 0, False)
    return ttw__native_pbkdf2(hash_name, password, salt, iterations, dklen, True)
"""

HMAC_SOURCE = """
class _hmac_HMAC:
    def __init__(self, name: str, digest_name: str, key: bytes, data: bytes, digest_size: int, block_size: int) -> None:
        self.name: str = name
        self.ttw__digest_name: str = digest_name
        self.ttw__key: bytes = key
        self.ttw__data: bytes = data
        self.digest_size: int = digest_size
        self.block_size: int = block_size

    def update(self: inout[Self], msg: bytes) -> None:
        self.ttw__data += msg

    def copy(self) -> Self:
        given, key, data = self.ttw__digest_name, self.ttw__key, self.ttw__data
        return _hmac_HMAC(self.name, given, key, data, self.digest_size, self.block_size)

    def digest(self) -> bytes:
        return ttw__native_hmac(self.ttw__digest_name, self.ttw__key, self.ttw__data)

    def hexdigest(self) -> str:
        return self.digest().hex()


def _hmac_new(key: bytes, msg: bytes | None = None, digestmod: str = "") -> _hmac_HMAC:
    if digestmod == "":
        raise TypeError("Missing required argument 'digestmod'.")
    name = ttw__native_digest_name(digestmod)
    data = b"" if msg is None else msg
    return _hmac_HMAC("hmac-" + name, name, key, data, ttw__native_size(name), ttw__native_block(name))


def _hmac_digest(key: bytes, msg: bytes, digest: str) -> bytes:
    return ttw__native_hmac(digest, key, msg)


def _hmac_compare_digest(a: typethon_T, b: typethon_T) -> bool:
    return ttw__native_equal(a, b)
"""

SECRETS_SOURCE = """
def _secrets_token_bytes(nbytes: int | None = None) -> bytes:
    if nbytes is None:
        return ttw__native_random_bytes(32)
    return ttw__native_random_bytes(nbytes)


def _secrets_token_hex(nbytes: int | None = None) -> str:
    raw: bytes = _secrets_token_bytes(nbytes)
    return raw.hex()


def _secrets_token_urlsafe(nbytes: int | None = None) -> str:
    raw: bytes = _secrets_token_bytes(nbytes)
    encoded: bytes = ttw__native_b64_encode(raw, b"-_")
    return encoded.rstrip(b"=").decode("ascii")


def _secrets_randbelow(exclusive_upper_bound: int) -> int:
    return ttw__native_random_below(exclusive_upper_bound)


def _secrets_compare_digest(a: typethon_T, b: typethon_T) -> bool:
    return ttw__native_equal(a, b)
"""

BASE64_SOURCE = """
def _base64_b64encode(s: bytes, altchars: bytes | None = None) -> bytes:
    return ttw__native_b64_encode(s, b"+/" if altchars is None else altchars)


def _base64_standard_b64encode(s: bytes) -> bytes:
    return ttw__native_b64_encode(s, b"+/")


def _base64_urlsafe_b64encode(s: bytes) -> bytes:
    return ttw__native_b64_encode(s, b"-_")


def _base64_b64decode(s: typethon_T, altchars: bytes | None = None, validate: bool = False) -> bytes:
    return ttw__native_b64_decode(s, b"+/" if altchars is None else altchars, validate)


def _base64_standard_b64decode(s: typethon_T) -> bytes:
    return ttw__native_b64_decode(s, b"+/", False)


def _base64_urlsafe_b64decode(s: typethon_T) -> bytes:
    return ttw__native_b64_decode(s, b"-_", False)


def _base64_b16encode(s: bytes) -> bytes:
    return s.hex().upper().encode("ascii")


def _base64_b16decode(s: typethon_T, casefold: bool = False) -> bytes:
    return ttw__native_unhex(s, casefold)
"""


def internal(module: str, name: str) -> str:
    return f"_{module}_{name}"


def constructor(name: str) -> str:
    size, block = ALGORITHMS[name]
    head = f'def {internal("hashlib", name)}(data: bytes = b"", usedforsecurity: bool = True) -> _hashlib_HASH:'
    return f'\n{head}\n    return _hashlib_HASH("{name}", {size}, {block}, data)\n'


def blake_constructor(name: str) -> str:
    size, block, salted = BLAKES[name]
    wrong = f'f"digest_size for {name.capitalize()} must be between 1 and {size} bytes, here it is {{digest_size}}"'
    outside = wrong if PYTHON >= DIGEST_SIZE_NAMED else f'"digest_size must be between 1 and {size} bytes"'
    return f"""
def {internal("hashlib", name)}(
    data: bytes = b"",
    *,
    digest_size: int = {size},
    key: bytes = b"",
    salt: bytes = b"",
    person: bytes = b"",
    usedforsecurity: bool = True,
) -> _hashlib_BLAKE2:
    if digest_size < 1 or digest_size > {size}:
        raise ValueError({outside})
    if len(salt) > {salted}:
        raise ValueError("maximum salt length is {salted} bytes")
    if len(person) > {salted}:
        raise ValueError("maximum person length is {salted} bytes")
    if len(key) > {size}:
        raise ValueError("maximum key length is {size} bytes")
    return _hashlib_BLAKE2("{name}", digest_size, {block}, key, salt, person, data)
"""


@cache
def source(module: str) -> str:
    if module == "hashlib":
        named = [*map(constructor, ALGORITHMS), *map(blake_constructor, BLAKES)]
        return HASH_CLASS + BLAKE_CLASS + "".join(named) + HASH_FUNCTIONS
    return {"hmac": HMAC_SOURCE, "secrets": SECRETS_SOURCE, "base64": BASE64_SOURCE}[module]


@cache
def given_names(module: str) -> list[str]:
    prefix = internal(module, "")
    defined = [n.name for n in ast.parse(source(module)).body if isinstance(n, ast.FunctionDef | ast.ClassDef)]
    return [name[len(prefix) :] for name in defined if name.startswith(prefix)]


def exports(module: str) -> frozenset[str]:
    return frozenset(name for name in given_names(module) if name not in HASH_CLASSES)


def unsupported(node: ast.AST, module: str, name: str) -> CompileError:
    return error_at(node, Code.UNRESOLVED_IMPORT, f"`{module}.{name}` is not supported")


class Imports:
    def __init__(self) -> None:
        self.modules: dict[str, str] = {}
        self.names: dict[str, str] = {}
        self.first: ast.stmt | None = None
        self.removed: list[ast.stmt] = []

    def used(self) -> list[str]:
        found = {*self.modules.values(), *(n.split("_")[1] for n in self.names.values())}
        return [m for m in HASH_MODULES if m in found]

    def keep_others(self, stmt: ast.Import) -> bool:
        ours = [a for a in stmt.names if a.name in HASH_MODULES]
        for a in ours:
            self.modules[a.asname or a.name] = a.name
        stmt.names = [a for a in stmt.names if a.name not in HASH_MODULES]
        return bool(ours)

    def take_from(self, stmt: ast.ImportFrom) -> None:
        module = stmt.module or ""
        for a in stmt.names:
            if a.name not in exports(module):
                raise unsupported(stmt, module, a.name)
            self.names[a.asname or a.name] = internal(module, a.name)

    def collect(self, tree: ast.Module) -> None:
        for stmt in tree.body:
            ours = False
            if isinstance(stmt, ast.Import):
                ours = self.keep_others(stmt)
            elif loads_from(stmt, HASH_MODULES):
                self.take_from(stmt)
                ours = True
            if ours:
                self.first = self.first or stmt
                self.removed.append(stmt)


def digest_constant(arg: ast.expr) -> ast.expr:
    if string_literal(arg) is not None:
        return arg
    named = arg.id.removeprefix(internal("hashlib", "")) if isinstance(arg, ast.Name) else ""
    if named in ALGORITHMS:
        return placed(ast.Constant(named), arg)
    raise error_at(arg, Code.INVALID_ARGUMENTS, "the hash is `hashlib.sha256` or another named function, or its name")


DIGEST_ARGUMENTS = {"_hmac_new": "digestmod", "_hmac_digest": "digest"}
DIGEST_POSITION = 2


class ImportedNames(Transformer):
    def __init__(self, names: Mapping[str, str], modules: Mapping[str, str]) -> None:
        self.names = names
        self.modules = modules

    def member(self, node: ast.Attribute, module: str, provided: str | None) -> ast.expr:
        if provided is None:
            raise unsupported(node, module, node.attr)
        if not isinstance(node.ctx, ast.Load):
            raise error_at(node, Code.UNRESOLVED_ATTRIBUTE, f"`{module}.{node.attr}` cannot be assigned")
        return loaded(provided, node)

    def visit_Name(self, node: ast.Name) -> ast.AST:
        if node.id not in self.names:
            return node
        if not isinstance(node.ctx, ast.Load):
            raise error_at(node, Code.NAME_CONFLICT, f"`{node.id}` is imported, so it cannot be assigned")
        return loaded(self.names[node.id], node)

    def visit_arg(self, node: ast.arg) -> ast.AST:
        if node.arg in self.names or node.arg in self.modules:
            raise error_at(node, Code.NAME_CONFLICT, f"`{node.arg}` is an imported name")
        return self.generic_visit(node)


class Rewriter(ImportedNames):
    def visit_Attribute(self, node: ast.Attribute) -> ast.AST:
        value = node.value
        if not (isinstance(value, ast.Name) and value.id in self.modules):
            return self.generic_visit(node)
        module = self.modules[value.id]
        return self.member(node, module, internal(module, node.attr) if node.attr in exports(module) else None)

    def visit_Call(self, node: ast.Call) -> ast.AST:
        self.generic_visit(node)
        keyword = DIGEST_ARGUMENTS.get(node.func.id) if isinstance(node.func, ast.Name) else None
        if keyword is None:
            return node
        if len(node.args) > DIGEST_POSITION:
            node.args[DIGEST_POSITION] = digest_constant(node.args[DIGEST_POSITION])
        for kw in node.keywords:
            if kw.arg == keyword:
                kw.value = digest_constant(kw.value)
        return node


def prelude(tree: ast.Module, modules: list[str], anchor: ast.stmt) -> list[ast.stmt]:
    texts = [IMPORTS[n] for n in IMPORTS if not imports_by_name(tree, n)]
    if "base64" in modules and not any(defines(s) and s.name == BASE64_ERROR for s in tree.body):
        texts.append(f"class {BASE64_ERROR}(ValueError):\n    pass\n")
    texts += [COMMON] if any(m in GENERIC for m in modules) else []
    texts += [source(m) for m in modules]
    return built("\n".join(texts), anchor_of([anchor]))


def check_import(stmt: ast.stmt) -> None:
    if loads_from(stmt, HASH_MODULES):
        Imports().take_from(stmt)


def expand_imports(tree: ast.Module, errors: Diagnostics) -> None:
    check_items(tree, check_import, errors)
    imports = Imports()
    imports.collect(tree)
    anchor = imports.first
    if anchor is None:
        return
    tree.body = [
        stmt
        for stmt in tree.body
        if not any(stmt is r for r in imports.removed) or (isinstance(stmt, ast.Import) and stmt.names)
    ]
    errors.shown[BASE64_ERROR] = "binascii.Error"
    errors.shown |= {internal(m, name): f"{m}.{name}" for m in imports.used() for name in given_names(m)}
    visit_items(tree, Rewriter(imports.names, imports.modules).visit, errors)
    start = after_imports(tree.body)
    tree.body[start:start] = prelude(tree, imports.used(), anchor)
