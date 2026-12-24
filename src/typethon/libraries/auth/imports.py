import ast
from collections.abc import Iterable

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import FILE_START, Diagnostics, error_at, help_only, span_of
from typethon.libraries.auth.hashing import ImportedNames, unsupported
from typethon.libraries.auth.jwt_prelude import ALGORITHMS, OPTIONS, REQUIRE, TIME_CALL, TIME_KEYS
from typethon.libraries.auth.jwt_prelude import LIBRARIES as TOKENS
from typethon.libraries.auth.jwt_prelude import SHOWN as TOKEN_NAMES
from typethon.libraries.auth.jwt_prelude import SOURCES as TOKEN_SOURCES
from typethon.libraries.auth.password_prelude import HASHERS, SCHEMES
from typethon.libraries.auth.password_prelude import LIBRARIES as PASSWORDS
from typethon.libraries.auth.password_prelude import SHOWN as PASSWORD_NAMES
from typethon.libraries.auth.password_prelude import SOURCES as PASSWORD_SOURCES
from typethon.middle.natives import MADE, Library, built
from typethon.syntax.astutil import anchor_of, placed
from typethon.syntax.calls import called_name, sole_argument
from typethon.syntax.expressions import display_items, int_literal, string_literal
from typethon.syntax.imports import imports_by_name
from typethon.syntax.new_nodes import called
from typethon.syntax.statements import after_imports, assigned_name
from typethon.syntax.walk import check_items, copied, visit_items

LIBRARIES: dict[str, Library] = {**TOKENS, **PASSWORDS}
SOURCES = {**TOKEN_SOURCES, **PASSWORD_SOURCES}
SHOWN = {**TOKEN_NAMES, **PASSWORD_NAMES}
ROOTS = frozenset(name.split(".")[0] for name in LIBRARIES)
FLAVORS = ("jwt", "jose")
TOKEN_CALLS = ("_jwt_encode", "_jwt_decode", "_jose_encode", "_jose_decode")
ALGORITHM_KEYWORDS = ("algorithm", "algorithms")
ALGORITHM_POSITION = 2
OPTIONS_POSITION = 3
POSITIONAL_LIMIT = 4
TYPE_IMPORT = "from typing import TypeVar"
OWN_IMPORT = "from typethon import own"
ADVICE = "typethon signs and verifies HS256, HS384 and HS512 only"
HASHER_ADVICE = "`PasswordHash` takes a tuple of `Argon2Hasher()` and `BcryptHasher()`, or `PasswordHash.recommended()`"


def ours(module: str) -> bool:
    return module.split(".")[0] in ROOTS


class Imports:
    def __init__(self) -> None:
        self.modules: dict[str, str] = {}
        self.names: dict[str, str] = {}
        self.needs: set[str] = set()
        self.first: ast.stmt | None = None

    def reach(self, node: ast.stmt, module: str) -> Library:
        library = LIBRARIES.get(module)
        if library is None:
            raise error_at(node, Code.UNRESOLVED_IMPORT, f"`{module}` is not supported; typethon has {supported()}")
        self.needs.update(library.needs)
        self.first = self.first or node
        return library

    def take_import(self, stmt: ast.Import) -> ast.Import | None:
        taken = [a for a in stmt.names if ours(a.name)]
        for alias in taken:
            root = alias.name.split(".")[0]
            self.reach(stmt, root)
            self.reach(stmt, alias.name)
            self.modules[alias.asname or root] = alias.name if alias.asname else root
        stmt.names = [a for a in stmt.names if not ours(a.name)]
        return stmt if stmt.names else None

    def take_from(self, stmt: ast.ImportFrom) -> None:
        module = stmt.module or ""
        library = self.reach(stmt, module)
        for alias in stmt.names:
            local = alias.asname or alias.name
            if alias.name in library.exports:
                self.names[local] = library.exports[alias.name]
            elif alias.name in library.modules:
                self.reach(stmt, library.modules[alias.name])
                self.modules[local] = library.modules[alias.name]
            else:
                raise unsupported(stmt, module, alias.name)

    def take(self, stmt: ast.stmt) -> ast.stmt | None:
        if isinstance(stmt, ast.Import):
            return self.take_import(stmt)
        if isinstance(stmt, ast.ImportFrom) and stmt.level == 0 and ours(stmt.module or ""):
            self.take_from(stmt)
            return None
        return stmt

    def collect(self, tree: ast.Module) -> list[ast.stmt]:
        kept = [self.take(stmt) for stmt in tree.body]
        return [stmt for stmt in kept if stmt is not None]


def supported() -> str:
    return ", ".join(sorted(ROOTS))


def constants_of(tree: ast.Module) -> dict[str, ast.expr]:
    assigns = [s for s in tree.body if isinstance(s, ast.Assign | ast.AnnAssign)]
    named = ((assigned_name(s), s.value) for s in assigns)
    return {name: value for name, value in named if name is not None and value is not None}


class Rewriter(ImportedNames):
    def __init__(self, imports: Imports, constants: dict[str, ast.expr]) -> None:
        super().__init__(imports.names, imports.modules)
        self.constants = constants
        self.tokens = any(flavor in imports.needs for flavor in FLAVORS)
        self.timed = False

    def module_of(self, node: ast.expr) -> str | None:
        if isinstance(node, ast.Name):
            return self.modules.get(node.id)
        if isinstance(node, ast.Attribute):
            parent = self.module_of(node.value)
            if parent is not None:
                return LIBRARIES[parent].modules.get(node.attr)
        return None

    def visit_Attribute(self, node: ast.Attribute) -> ast.AST:
        parent = self.module_of(node.value)
        if parent is None:
            return self.generic_visit(node)
        return self.member(node, parent, LIBRARIES[parent].exports.get(node.attr))

    def visit_Name(self, node: ast.Name) -> ast.AST:
        if node.id in self.modules:
            raise error_at(node, Code.UNSUPPORTED_SYNTAX, f"`{node.id}` is a module; write `{node.id}.NAME`")
        return super().visit_Name(node)

    def timed_value(self, key: ast.expr | None, value: ast.expr) -> ast.expr:
        if not (self.tokens and key is not None and string_literal(key) in TIME_KEYS) or int_literal(value) is not None:
            return value
        self.timed = True
        return called(TIME_CALL, [value], value)

    def visit_Dict(self, node: ast.Dict) -> ast.AST:
        self.generic_visit(node)
        node.values = [self.timed_value(k, v) for k, v in zip(node.keys, node.values, strict=True)]
        return node

    def visit_Assign(self, node: ast.Assign) -> ast.AST:
        self.generic_visit(node)
        target = node.targets[0]
        if len(node.targets) == 1 and isinstance(target, ast.Subscript):
            node.value = self.timed_value(target.slice, node.value)
        return node

    def literal(self, e: ast.expr) -> ast.expr:
        return self.constants.get(e.id, e) if isinstance(e, ast.Name) else e

    def algorithm_names(self, e: ast.expr) -> list[str] | None:
        value = self.literal(e)
        items = display_items(value) or [value]
        names = [string_literal(self.literal(item)) for item in items]
        return None if any(n is None for n in names) else [n for n in names if n is not None]

    def check_algorithms(self, value: ast.expr) -> None:
        for name in self.algorithm_names(value) or ():
            if name not in ALGORITHMS:
                raise error_at(value, Code.INVALID_ARGUMENTS, f"{ADVICE}, not {name}")

    def check_options(self, name: str, value: ast.expr) -> None:
        held = self.literal(value)
        for key in held.keys if isinstance(held, ast.Dict) else ():
            option = None if key is None else string_literal(key)
            if key is None or option is None or is_option(name, option):
                continue
            message = f"`{option}` is not an option of `{SHOWN[name]}`, so nothing would read it"
            raise error_at(key, Code.INVALID_ARGUMENTS, message, help_only(f"it has {', '.join(OPTIONS[name])}"))

    def check_token_call(self, name: str, node: ast.Call) -> None:
        if len(node.args) > POSITIONAL_LIMIT:
            raise error_at(node, Code.INVALID_ARGUMENTS, "pass everything after the first four arguments by keyword")
        if len(node.args) > ALGORITHM_POSITION:
            self.check_algorithms(node.args[ALGORITHM_POSITION])
        for keyword in node.keywords:
            if keyword.arg in ALGORITHM_KEYWORDS:
                self.check_algorithms(keyword.value)
        if name in OPTIONS:
            for value in (*node.args[OPTIONS_POSITION:], *(kw.value for kw in node.keywords if kw.arg == "options")):
                self.check_options(name, value)

    def check_schemes(self, node: ast.Call) -> None:
        given = [kw.value for kw in node.keywords if kw.arg == "schemes"] or node.args[:1]
        for value in given:
            for name in self.algorithm_names(value) or ():
                if name not in SCHEMES:
                    raise error_at(value, Code.INVALID_ARGUMENTS, f"typethon hashes with the {SCHEMES[0]} scheme only")

    def hashers(self, node: ast.Call) -> ast.Call:
        items = hasher_items(node)
        found = {item.func.id: item for item in items or () if isinstance(item.func, ast.Name)}
        if items is None or len(found) != len(items):
            raise error_at(node, Code.INVALID_ARGUMENTS, HASHER_ADVICE)
        order = [HASHERS[name] for name in found]
        names = [placed(ast.Constant(order[i] if i < len(order) else ""), node) for i in range(2)]
        made = [found.get(name) or called(name, [], node) for name in HASHERS]
        return placed(ast.Call(node.func, [*names, *made], []), node)

    def visit_Call(self, node: ast.Call) -> ast.AST:
        self.generic_visit(node)
        name = called_name(node) or ""
        if name in TOKEN_CALLS:
            self.check_token_call(name, node)
        elif name == "CryptContext":
            self.check_schemes(node)
        elif name == "PasswordHash":
            return self.hashers(node)
        return node


def is_option(function: str, name: str) -> bool:
    return name in OPTIONS[function] or (f"{REQUIRE}exp" in OPTIONS[function] and name.startswith(REQUIRE))


def called_hasher(item: ast.expr) -> bool:
    return isinstance(item, ast.Call) and isinstance(item.func, ast.Name) and item.func.id in HASHERS and not item.args


def hasher_items(node: ast.Call) -> list[ast.Call] | None:
    given = sole_argument(node)
    if not isinstance(given, ast.Tuple | ast.List) or not given.elts:
        return None
    items = [item for item in given.elts if isinstance(item, ast.Call) and called_hasher(item)]
    return items if len(items) == len(given.elts) else None


def provided(keys: Iterable[str]) -> dict[str, str]:
    found: dict[str, str] = {}
    for key in keys:
        for node in ast.parse(SOURCES[key]).body:
            if isinstance(node, ast.FunctionDef | ast.ClassDef) and not node.name.startswith(MADE):
                found[node.name] = key
    return found


def defined(body: list[ast.stmt]) -> dict[str, ast.stmt]:
    found: dict[str, ast.stmt] = {}
    for stmt in body:
        if isinstance(stmt, ast.FunctionDef | ast.ClassDef):
            found[stmt.name] = stmt
        elif isinstance(stmt, ast.Assign):
            found.update({t.id: stmt for t in stmt.targets if isinstance(t, ast.Name)})
        elif (name := assigned_name(stmt)) is not None:
            found[name] = stmt
    return found


def check_names(tree: ast.Module, keys: list[str], errors: Diagnostics) -> None:
    known, taken = len(errors.found), provided(keys)
    for name, stmt in defined(tree.body).items():
        if name in taken:
            message = f"`{name}` is a name of the `{taken[name]}` library the program imports; rename it"
            errors.record(error_at(stmt, Code.NAME_CONFLICT, message))
    errors.settle_after(known, tree)


def needs_of(stmt: ast.stmt) -> set[str]:
    imports = Imports()
    if isinstance(stmt, ast.Import | ast.ImportFrom):
        imports.take(copied(stmt))
    return imports.needs


def check_flavors(tree: ast.Module, errors: Diagnostics) -> None:
    known, later = len(errors.found), set[str]()
    for stmt in reversed(tree.body):
        found = needs_of(stmt) & {*FLAVORS}
        later |= found
        if found and len(later) == len(FLAVORS):
            message = "`jwt` and `jose` both define `ExpiredSignatureError`; use one"
            errors.record(error_at(stmt, Code.NAME_CONFLICT, message))
    errors.settle_after(known, tree)


def wanted(imports: Imports, rewriter: Rewriter) -> list[str]:
    needs = imports.needs | ({"jwt_time"} if rewriter.timed else set())
    return [key for key in SOURCES if key in needs]


def prelude(tree: ast.Module, keys: list[str], anchor: ast.stmt) -> list[ast.stmt]:
    texts = [TYPE_IMPORT] if "jwt_time" in keys and not imports_by_name(tree, "TypeVar") else []
    texts += [OWN_IMPORT] if "pwdlib" in keys and not imports_by_name(tree, "own") else []
    return built("\n".join([*texts, *(SOURCES[key] for key in keys)]), anchor_of([anchor]))


def lower_auth(tree: ast.Module, errors: Diagnostics) -> bool:
    check_items(tree, needs_of, errors)
    check_flavors(tree, errors)
    imports = Imports()
    tree.body = imports.collect(tree)
    anchor = imports.first
    if anchor is None:
        return False
    rewriter = Rewriter(imports, constants_of(tree))
    visit_items(tree, rewriter.visit, errors)
    keys = wanted(imports, rewriter)
    check_names(tree, keys, errors)
    start = after_imports(tree.body)
    tree.body[start:start] = prelude(tree, keys, anchor)
    errors.shown.update(SHOWN)
    if errors.library_at == FILE_START:
        errors.library_at = span_of(anchor)
    return rewriter.tokens
