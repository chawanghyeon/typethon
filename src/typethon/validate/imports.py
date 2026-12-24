import __future__

import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    Applicability,
    CompileError,
    Edit,
    Fix,
    deleted_lines,
    error_at,
    help_only,
    inside_library,
    replaced,
)
from typethon.middle.library import Libraries
from typethon.middle.types import KEY_KINDS
from typethon.syntax.imports import Imported, imported_by
from typethon.syntax.walk import walk

NO_MODULE = help_only("`typethon explain unresolved-import` lists the modules it has")
ALLOWED_IMPORTS = {
    *(("__future__", name) for name in __future__.all_feature_names),
    ("abc", "ABC"),
    ("abc", "abstractmethod"),
    ("collections.abc", "AsyncGenerator"),
    ("collections.abc", "AsyncIterator"),
    ("collections.abc", "Callable"),
    ("collections.abc", "Iterable"),
    ("collections.abc", "Generator"),
    ("collections.abc", "Iterator"),
    ("collections.abc", "Mapping"),
    ("collections.abc", "Sequence"),
    ("contextlib", "aclosing"),
    ("contextlib", "asynccontextmanager"),
    ("contextlib", "contextmanager"),
    ("dataclasses", "asdict"),
    ("dataclasses", "dataclass"),
    ("dataclasses", "field"),
    ("enum", "Enum"),
    ("enum", "IntEnum"),
    ("enum", "StrEnum"),
    ("enum", "auto"),
    ("enum", "unique"),
    ("typethon", "inout"),
    ("typethon", "own"),
    ("typethon", "borrow"),
    ("typing", "Any"),
    ("typing", "ClassVar"),
    ("typing", "Annotated"),
    ("typing", "Final"),
    ("typing", "Generic"),
    ("typing", "Literal"),
    ("typing", "NamedTuple"),
    ("typing", "Never"),
    ("typing", "NewType"),
    ("typing", "NoReturn"),
    ("typing", "Optional"),
    ("typing", "Protocol"),
    ("typing", "Self"),
    ("typing", "TypeAlias"),
    ("typing", "TypeVar"),
    ("typing", "Union"),
}


UNSUPPORTED_IMPORTS = {
    ("typing", "cast"): "`cast` claims a type nobody checked; narrow with `isinstance` or `is None`, or convert it",
    ("typing", "overload"): "write one function with a union parameter, or one function for each signature",
    ("typing", "assert_never"): "a `match` that leaves a value uncovered is already an error",
    ("typing", "assert_type"): "`ty check` and mypy read it, and the compiler already checks every type",
    ("typing", "reveal_type"): "the compiler prints no types of a correct program",
    ("collections.abc", "Collection"): "write the `list[T]`, `set[T]` or `dict[K, V]` the function takes",
    ("collections.abc", "Hashable"): f"write the type the key has: {KEY_KINDS}",
    ("collections.abc", "MutableSequence"): "write `list[T]`, which the function changes through `inout`",
    ("collections.abc", "MutableMapping"): "write `dict[K, V]`, which the function changes through `inout`",
    ("dataclasses", "InitVar"): "an `InitVar` is a parameter of `__init__` that is no field; write a field instead",
    ("enum", "IntFlag"): "an `IntFlag` also acts as an int in `|`, comparisons and `str`; use `Flag`",
}


LOWERED_IMPORTS = {
    ("enum", "Flag"),
}
IMPORTED_NAMES = {name: module for module, name in ALLOWED_IMPORTS if module != "__future__"}


OWN_JSON = "typethon writes JSON itself, as `JSONResponse` does"
REJECTED = {
    "threading": "typethon runs one thread, as its borrow checker assumes; "
    "use `asyncio.create_task` for work that overlaps",
    "queue": "typethon runs one thread, so a queue between threads has no use; use `asyncio.Queue` between tasks",
    "pickle": "it writes any object of the program and reads back whatever type the file holds; "
    "write `json` (`import json`) or a model's `model_dump_json`",
    "inspect": "a function's signature is fixed when compiling, and no typed signature describes what it reads",
    "socket": "a socket call blocks the event loop; use `asyncio.open_connection` and `asyncio.start_server`",
    "sse_starlette": "write a route that yields, with `response_class=EventSourceResponse` of `fastapi.sse`",
    "traceback": "typethon keeps no stack frames, so there is no traceback to format or print; "
    'write `f"{type(e).__name__}: {e}"` or read `e.__cause__`',
    "flask": "it answers requests through WSGI, which the web runtime of typethon does not run",
    "a2wsgi": "it runs a WSGI app inside another, and typethon serves one program",
    "strawberry": "it builds a GraphQL schema when the program runs",
    "opentelemetry": "it sends spans and metrics to a collector when the program runs",
    "orjson": OWN_JSON,
    "ujson": OWN_JSON,
}
CORE_MODULES = ("copy",)


DEPRECATED_ALIASES = {"Dict": "dict", "List": "list", "Set": "set", "Tuple": "tuple"}


UNTYPED = ("object",)
NO_RETURN = ("NoReturn", "Never")


UNTYPED_ADVICE = (
    "write the type the value has: a union such as `int | str`, a class, or a type variable of a generic function"
)


def lowered_imports(libraries: Libraries) -> set[tuple[str, str]]:
    return LOWERED_IMPORTS | {(module, name) for module, names in libraries.rewritten.items() for name in names}


def importable(module: str, name: str, libraries: Libraries) -> bool:
    return libraries.imports.get(name) == module or (module, name) in ALLOWED_IMPORTS | lowered_imports(libraries)


def end_line(tree: ast.Module) -> int:
    written = [node for node in tree.body if not inside_library(node)]
    return (written[-1].end_lineno or 0) + 1 if written else 1


def without_name(node: ast.ImportFrom, alias: ast.alias) -> Edit:
    kept = [a.name for a in node.names if a is not alias]
    return replaced(node, f"from typing import {', '.join(kept)}") if kept else deleted_lines(node)


def moved_to_abc(node: ast.ImportFrom, alias: ast.alias) -> Fix:
    said = f"write `from collections.abc import {alias.name}`"
    return Fix(said, Applicability.SAFE, (without_name(node, alias),), (("collections.abc", alias.name),))


def without_alias(node: ast.ImportFrom, alias: ast.alias, tree: ast.Module, builtin: str) -> Fix:
    statement = without_name(node, alias)
    uses = [replaced(n, builtin) for n in walk(tree) if isinstance(n, ast.Name) and n.id == alias.name]
    return Fix(f"write `{builtin}[...]`", Applicability.SAFE, (statement, *uses))


def renamed_import(node: ast.stmt, alias: ast.alias) -> CompileError:
    return error_at(node, Code.INVALID_IMPORT, f"`{alias.name}` is imported under its own name, without `as`")


def deprecated_alias(node: ast.AST, name: str, fix: Fix) -> CompileError:
    return error_at(node, Code.DEPRECATED_ALIAS, f"`typing.{name}` is deprecated since Python 3.9 (PEP 585)", fix)


def provided_plainly(i: Imported, libraries: Libraries) -> bool:
    return not i.whole and not i.aliased and importable(i.module, i.name, libraries)


def provided_modules(libraries: Libraries) -> set[str]:
    plain = {*(m for m, _ in ALLOWED_IMPORTS), *libraries.homes.values()}
    return {*CORE_MODULES, *libraries.standing, *libraries.packages, *libraries.sources, *plain}


def moved_name(node: ast.stmt, i: Imported, tree: ast.Module) -> CompileError | None:
    if not isinstance(node, ast.ImportFrom) or i.module != "typing":
        return None
    if i.name in DEPRECATED_ALIASES:
        return deprecated_alias(node, i.name, without_alias(node, i.alias, tree, DEPRECATED_ALIASES[i.name]))
    if ("collections.abc", i.name) in ALLOWED_IMPORTS:
        return deprecated_alias(node, i.name, moved_to_abc(node, i.alias))
    return None


def reason_for(module: str, name: str, libraries: Libraries) -> str | None:
    root = (module or name).partition(".")[0]
    if root in REJECTED:
        return f"typethon has no `{root}`: {REJECTED[root]}"
    found = f"{module}.{name}"
    if (module, name) in UNSUPPORTED_IMPORTS:
        return f"typethon has no `{found}`: {UNSUPPORTED_IMPORTS[module, name]}"
    given = {(m, n) for n, m in libraries.imports.items()} | ALLOWED_IMPORTS
    names = [f"`{n}`" for m, n in sorted(given | lowered_imports(libraries)) if m == module]
    return f"typethon has no `{found}`; `{module}` provides {', '.join(names)}" if names else None


def unavailable_import(node: ast.Import | ast.ImportFrom, tree: ast.Module, libraries: Libraries) -> CompileError:
    listed = provided_modules(libraries)
    left = [i for i in imported_by(node) if not provided_plainly(i, libraries)]
    refused = next((i for i in left if i.module not in listed), left[0])
    if refused.aliased and refused.module in listed:
        return renamed_import(node, refused.alias)
    moved = moved_name(node, refused, tree)
    if moved is not None:
        return moved
    module, name = "" if refused.whole else refused.module, refused.name
    reason = reason_for(module, name, libraries)
    if reason is not None:
        return error_at(node, Code.UNRESOLVED_IMPORT, reason)
    return error_at(node, Code.UNRESOLVED_IMPORT, f"typethon has no module `{module or name}`", NO_MODULE)


def untyped_error(node: ast.AST, name: str, code: Code) -> CompileError:
    message = f"`{name}` stands for every type, and typethon types each value strictly"
    return error_at(node, code, message, help_only(UNTYPED_ADVICE))


def misplaced_no_return(node: ast.AST, name: str) -> CompileError:
    return error_at(
        node,
        Code.INVALID_TYPE_FORM,
        f"`{name}` is only what a function returns: no value has this type",
        help_only(f"write it after `->`, or as the result of a parameter `Callable[[...], {name}]`"),
    )


def imported(node: ast.stmt) -> str | None:
    found = imported_by(node)
    return found[0].module if len(found) == 1 and found[0].whole and not found[0].aliased else None


def is_allowed_import(node: ast.stmt, libraries: Libraries) -> bool:
    return isinstance(node, ast.ImportFrom) and all(provided_plainly(i, libraries) for i in imported_by(node))


REFUSED_BUILTINS = {
    "memoryview": (
        "`memoryview` is not supported: a view of a buffer would share its storage with the buffer",
        "slice the `bytes`, which copies the part",
    ),
    "id": (
        "`id` is not supported: a value has no address a program may read, as the compiler moves and copies values",
        "compare values with `==`, or keep an index or a key to tell objects apart",
    ),
    "slice": (
        "`slice` is not supported: a slice is written inside `[...]`, where the compiler checks its bounds",
        "write `xs[a:b:c]`",
    ),
    "callable": (
        "`callable` is a function that tests a value, not a type",
        "annotate the parameter `Callable[...]`",
    ),
    "vars": ("`vars` is not supported: objects hold no dict of attributes", "read the fields by name"),
    "globals": ("`globals` is not supported: names are resolved when the program compiles", "use the name itself"),
    "locals": ("`locals` is not supported: names are resolved when the program compiles", "use the name itself"),
    "eval": ("`eval` is not supported: the program is compiled before it runs", "write the expression in the program"),
    "exec": ("`exec` is not supported: the program is compiled before it runs", "write the code in the program"),
    "compile": ("`compile` is not supported: the program is compiled before it runs", "write the code in the program"),
}
