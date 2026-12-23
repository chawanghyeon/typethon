import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    Applicability,
    CompileError,
    Fix,
    deleted_lines,
    error_at,
    help_only,
    inside_library,
    replaced,
)
from typethon.middle.datetimes import TEMPORAL_IMPORTS
from typethon.middle.library import Libraries
from typethon.middle.types import KEY_KINDS
from typethon.syntax.imports import Imported, imported_by
from typethon.syntax.walk import walk

HASH_MODULES = ("hashlib", "hmac", "secrets", "base64")
REWRITTEN_MODULES = ("fastapi", "json", "pydantic", "pydantic_settings")
ALLOWED_IMPORTS = {
    ("__future__", "annotations"),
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
    (
        "functools",
        "cached_property",
    ): "`cached_property` writes into the object when first read, which `self` cannot do",
}


LOWERED_IMPORTS = {
    ("dataclasses", "astuple"),
    ("dataclasses", "fields"),
    ("dataclasses", "is_dataclass"),
    ("dataclasses", "replace"),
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
CORE_MODULES = ("asyncio", "copy", "datetime")


DEPRECATED_ALIASES = {"Dict": "dict", "List": "list", "Set": "set", "Tuple": "tuple"}


UNTYPED = ("object",)
NO_RETURN = ("NoReturn", "Never")


UNTYPED_ADVICE = (
    "write the type the value has: a union such as `int | str`, a class, or a type variable of a generic function"
)


def importable(module: str, name: str, libraries: Libraries) -> bool:
    return (
        libraries.imports.get(name) == module or (module, name) in ALLOWED_IMPORTS | TEMPORAL_IMPORTS | LOWERED_IMPORTS
    )


def end_line(tree: ast.Module) -> int:
    written = [node for node in tree.body if not inside_library(node)]
    return (written[-1].end_lineno or 0) + 1 if written else 1


def without_alias(node: ast.ImportFrom, alias: ast.alias, tree: ast.Module, builtin: str) -> Fix:
    kept = [a.name for a in node.names if a is not alias]
    statement = replaced(node, f"from typing import {', '.join(kept)}") if kept else deleted_lines(node)
    uses = [replaced(n, builtin) for n in walk(tree) if isinstance(n, ast.Name) and n.id == alias.name]
    return Fix(f"write `{builtin}[...]`", Applicability.SAFE, (statement, *uses))


def renamed_import(node: ast.stmt, alias: ast.alias) -> CompileError:
    return error_at(node, Code.INVALID_IMPORT, f"`{alias.name}` is imported under its own name, without `as`")


def deprecated_alias(node: ast.AST, name: str, fix: Fix) -> CompileError:
    return error_at(node, Code.DEPRECATED_ALIAS, f"`typing.{name}` is deprecated since Python 3.9 (PEP 585)", fix)


def provided_plainly(i: Imported, libraries: Libraries) -> bool:
    return not i.whole and not i.aliased and importable(i.module, i.name, libraries)


def unavailable_import(node: ast.Import | ast.ImportFrom, tree: ast.Module, libraries: Libraries) -> CompileError:
    refused = next(i for i in imported_by(node) if not provided_plainly(i, libraries))
    if refused.aliased:
        return renamed_import(node, refused.alias)
    module, name = "" if refused.whole else refused.module, refused.name
    if isinstance(node, ast.ImportFrom) and module == "typing" and name in DEPRECATED_ALIASES:
        fix = without_alias(node, refused.alias, tree, DEPRECATED_ALIASES[name])
        return deprecated_alias(node, name, fix)
    found = f"{module}.{name}" if module else name
    root = (module or name).partition(".")[0]
    if root in REJECTED:
        return error_at(node, Code.UNRESOLVED_IMPORT, f"typethon has no `{root}`: {REJECTED[root]}")
    if (module, name) in UNSUPPORTED_IMPORTS:
        reason = UNSUPPORTED_IMPORTS[module, name]
        return error_at(node, Code.UNRESOLVED_IMPORT, f"typethon has no `{found}`: {reason}")
    given = {(m, n) for n, m in libraries.imports.items()} | ALLOWED_IMPORTS
    names = [f"`{n}`" for m, n in sorted(given | TEMPORAL_IMPORTS | LOWERED_IMPORTS) if m == module]
    listed = {*CORE_MODULES, *HASH_MODULES, *libraries.whole, *REWRITTEN_MODULES, *(m for m, _ in given)}
    modules = [f"`{m}`" for m in sorted(listed)]
    provides = f"`{module}` provides {', '.join(names)}" if names else f"it has the modules {', '.join(modules)}"
    return error_at(node, Code.UNRESOLVED_IMPORT, f"typethon has no `{found}`; {provides}")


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
