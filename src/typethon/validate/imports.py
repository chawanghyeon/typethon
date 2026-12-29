import __future__

import ast
import builtins
import sys
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, replace
from pathlib import Path

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    Applicability,
    CompileError,
    Diagnostics,
    Edit,
    FileTop,
    Fix,
    deleted_lines,
    error_at,
    help_only,
    inside_library,
    replaced,
)
from typethon.middle.library import Libraries
from typethon.middle.types import KEY_KINDS
from typethon.syntax.annotation_parts import quoted_parts, renamed_inside
from typethon.syntax.astutil import tree_text
from typethon.syntax.claimed_types import CAST, without_casts
from typethon.syntax.expressions import named
from typethon.syntax.import_forms import defined_names
from typethon.syntax.imports import GUARD, PACKAGE, Imported, imported_by, imports_in
from typethon.syntax.needless_locks import THREADING, locks_taken, without_locks
from typethon.syntax.needless_tracebacks import TRACEBACK, is_traceback, without_tracebacks
from typethon.syntax.overloads import OVERLOAD, without_overloads
from typethon.syntax.scopes import names_inside
from typethon.syntax.walk import own_nodes, walk

NESTED_IMPORT = "an import stands at the top of the file: typethon joins the modules of a program when it compiles"
NO_MODULE = help_only("`typethon explain unresolved-import` lists the modules it has")
ALLOWED_IMPORTS = {
    *(("__future__", name) for name in __future__.all_feature_names),
    ("abc", "ABC"),
    ("abc", "abstractmethod"),
    ("collections.abc", "AsyncGenerator"),
    ("collections.abc", "AsyncIterator"),
    ("collections.abc", "Awaitable"),
    ("collections.abc", "Callable"),
    ("collections.abc", "Coroutine"),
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
    ("typing", "cast"): "`cast` claims an unchecked type; write `x: T = value`, which checks it, or test `isinstance`",
    ("typing", "overload"): "write one function with a union parameter, or one function for each signature",
    ("typing", "assert_type"): "`ty check` and mypy read it, and the compiler already checks every type",
    ("typing", "reveal_type"): "the compiler prints no types of a correct program",
    ("collections.abc", "Collection"): "write the `list[T]`, `set[T]` or `dict[K, V]` the function takes",
    ("collections.abc", "Hashable"): f"write the type the key has: {KEY_KINDS}",
    ("dataclasses", "InitVar"): "an `InitVar` is a parameter of `__init__` that is no field; write a field instead",
    (
        "types",
        "NoneType",
    ): "write `None` in an annotation, and test `x is None` beside any `isinstance`",
    ("enum", "IntFlag"): "an `IntFlag` also acts as an int in `|`, comparisons and `str`; use `Flag`",
    ("types", "MappingProxyType"): "keep the dict itself; a parameter written `Mapping[K, V]` or `dict[K, V]` is "
    "read-only already",
    ("types", "SimpleNamespace"): "its fields have no types; write a `@dataclass` that names them",
}


LOWERED_IMPORTS = {
    ("collections.abc", "MutableMapping"),
    ("collections.abc", "MutableSequence"),
    ("collections.abc", "MutableSet"),
    ("collections.abc", "Set"),
    ("enum", "Flag"),
    ("typing", "BinaryIO"),
    ("typing", "IO"),
    ("typing", "TextIO"),
    ("typing", "assert_never"),
}
IMPORTED_NAMES = {name: module for module, name in ALLOWED_IMPORTS if module != "__future__"}


OWN_JSON = "typethon writes JSON itself, as `JSONResponse` does"
REJECTED = {
    "threading": "typethon runs one thread, as its borrow checker assumes; "
    "use `asyncio.create_task` for work that overlaps",
    "concurrent": "one thread runs the program, so calls do not overlap in others; call the function in a loop, or "
    "make it an `async def` and use `asyncio.gather` when it waits for the network",
    "multiprocessing": "a second process gets a copy of the program's objects, which no type describes; call the "
    "function in a loop, or start another program with `subprocess.run`",
    "importlib": "every module of the program is known when it is compiled; write `import` at the top of the file, and "
    "read a file beside this one through `Path(__file__).parent`",
    "types": "it names the objects of the interpreter; write `Callable[...]`, a class or a `@dataclass` in their place",
    "builtins": "a builtin is read by its own name",
    "weakref": "each object has one owner, so nothing keeps it alive in secret; keep its key and look it up",
    "gc": "each object is freed when its owner ends, so there is no collector",
    "array": "write `list[int]` or `list[float]`, which holds its numbers side by side, or `bytearray`",
    "queue": "typethon runs one thread, so a queue between threads has no use; use `asyncio.Queue` between tasks",
    "pickle": "it writes any object of the program and reads back whatever type the file holds; "
    "write `json` (`import json`) or a model's `model_dump_json`",
    "sse_starlette": "write a route that yields, with `response_class=EventSourceResponse` of `fastapi.sse`",
    "traceback": "typethon keeps no stack frames, so there is no traceback to format or print; "
    'write `f"{type(e).__name__}: {e}"` or read `e.__cause__`',
    "flask": "it answers requests through WSGI, which the web runtime of typethon does not run",
    "a2wsgi": "it runs a WSGI app inside another, and typethon serves one program",
    "strawberry": "it builds a GraphQL schema when the program runs",
    "opentelemetry": "it sends spans and metrics to a collector when the program runs",
    "optparse": "write `argparse`, whose `add_argument` takes what `add_option` does; `parse_args` gives one namespace",
    "select": "give a socket a deadline with `settimeout`, or wait for several at once with `asyncio`",
    "orjson": OWN_JSON,
    "ujson": OWN_JSON,
}
CORE_MODULES = {"copy": frozenset(("copy", "deepcopy"))}


DEPRECATED_ALIASES = {
    "Dict": "dict",
    "FrozenSet": "frozenset",
    "List": "list",
    "Set": "set",
    "Text": "str",
    "Tuple": "tuple",
    "Type": "type",
}
ABSTRACT_SET = ("collections.abc", "Set")


UNTYPED = ("object",)
NO_RETURN = ("NoReturn", "Never")


UNTYPED_ADVICE = (
    "write the type the value has: `Any` for a JSON value, a union such as `int | str`, a class, or a type variable "
    "of a generic function"
)


def lowered_imports(libraries: Libraries) -> set[tuple[str, str]]:
    return LOWERED_IMPORTS | {(module, name) for module, names in libraries.rewritten.items() for name in names}


def importable(module: str, name: str, libraries: Libraries) -> bool:
    return libraries.imports.get(name) == module or (module, name) in ALLOWED_IMPORTS | lowered_imports(libraries)


def end_line(tree: ast.Module) -> int:
    written = [node for node in tree.body if not inside_library(node)]
    return (written[-1].end_lineno or 0) + 1 if written else 1


def written_import(node: ast.stmt, tree: ast.Module) -> ast.ImportFrom | None:
    place = (node.lineno, node.col_offset)
    return next((s for s in tree.body if isinstance(s, ast.ImportFrom) and (s.lineno, s.col_offset) == place), None)


def without_name(statement: ast.ImportFrom, name: str) -> Edit:
    kept = [tree_text(a) for a in statement.names if a.name != name]
    left = f"from {statement.module} import {', '.join(kept)}"
    return replaced(statement, left) if kept else deleted_lines(statement)


def types_written(nodes: list[ast.AST]) -> list[ast.expr]:
    notes = [getattr(n, part, None) for n in nodes for part in ("annotation", "returns")]
    claimed = [n.args[0] for n in nodes if isinstance(n, ast.Call) and named(n.func, (CAST,)) and n.args]
    return [*(note for note in notes if isinstance(note, ast.expr)), *claimed]


def renamed_uses(tree: ast.Module, name: str, wanted: str) -> list[Edit]:
    if name == wanted:
        return []
    nodes = list(walk(tree))
    quoted = [(q, renamed_inside(q, name, wanted)) for t in types_written(nodes) for q in quoted_parts(t)]
    found = [replaced(n, wanted) for n in nodes if named(n, (name,))]
    return [*found, *(replaced(q, text) for q, text in quoted if text is not None)]


def moved_import(node: ast.stmt, name: str, home: tuple[str, str], tree: ast.Module) -> Fix:
    module, wanted = home
    statement, needs = written_import(node, tree), (home,)
    line = f"from {module} import {wanted}"
    edit = replaced(node, wanted) if statement is None else without_name(statement, name)
    if statement is not None and any(i.whole and i.module == module for i in imports_in(tree)):
        edit, needs = replace(edit, content=f"{line}\n{edit.content}"), ()
    uses = [] if statement is None else renamed_uses(tree, name, wanted)
    return Fix(f"write `{line}`", Applicability.SAFE, (edit, *uses), needs)


def without_alias(node: ast.stmt, name: str, tree: ast.Module) -> Fix:
    builtin, statement = DEPRECATED_ALIASES[name], written_import(node, tree)
    uses = renamed_uses(tree, name, builtin)
    edits = (replaced(node, builtin),) if statement is None else (without_name(statement, name), *uses)
    return Fix(builtin_help(builtin), Applicability.SAFE, edits)


def builtin_help(builtin: str) -> str:
    return "write `str`" if builtin == "str" else f"write `{builtin}[...]`"


def renamed_import(node: ast.stmt, alias: ast.alias) -> CompileError:
    return error_at(node, Code.INVALID_IMPORT, f"`{alias.name}` is imported under its own name, without `as`")


def deprecated_alias(node: ast.AST, name: str, fix: Fix) -> CompileError:
    return error_at(node, Code.DEPRECATED_ALIAS, f"`typing.{name}` is deprecated since Python 3.9 (PEP 585)", fix)


def provided_plainly(i: Imported, libraries: Libraries) -> bool:
    return not i.whole and not i.aliased and importable(i.module, i.name, libraries)


def provided_modules(libraries: Libraries) -> set[str]:
    plain = {*(m for m, _ in ALLOWED_IMPORTS), *libraries.homes.values()}
    return {*CORE_MODULES, *libraries.standing, *libraries.packages, *libraries.sources, *plain} - vars(builtins).keys()


def members_provided(module: str, libraries: Libraries) -> frozenset[str]:
    return CORE_MODULES.get(module) or libraries.provided.get(module, frozenset())


def moved_name(node: ast.stmt, i: Imported, text: str, libraries: Libraries) -> CompileError | None:
    if not isinstance(node, ast.ImportFrom) or i.module != "typing":
        return None
    if i.name in DEPRECATED_ALIASES:
        return deprecated_alias(node, i.name, without_alias(node, i.name, ast.parse(text)))
    abstract = ("collections.abc", i.name)
    home = abstract if abstract in ALLOWED_IMPORTS | LOWERED_IMPORTS else libraries.typing_names.get(i.name)
    home = ABSTRACT_SET if i.name == "AbstractSet" else home
    if home is not None:
        return deprecated_alias(node, i.name, moved_import(node, i.name, home, ast.parse(text)))
    return None


def refusal(root: str) -> str:
    return f"typethon has no `{root}`: {REJECTED[root]}"


def misplaced_name(node: ast.stmt, i: Imported, text: str) -> CompileError | None:
    home = IMPORTED_NAMES.get(i.name)
    explained = i.whole or (i.module, i.name) in UNSUPPORTED_IMPORTS
    if home is None or home == i.module or i.module not in IMPORTED_NAMES.values() or explained:
        return None
    message = f"`{i.name}` is a name of `{home}`, not of `{i.module}`"
    return error_at(node, Code.UNRESOLVED_IMPORT, message, moved_import(node, i.name, (home, i.name), ast.parse(text)))


def reason_for(module: str, name: str, libraries: Libraries) -> str | None:
    root, found = (module or name).partition(".")[0], f"{module}.{name}"
    if (module, name) in UNSUPPORTED_IMPORTS:
        return f"typethon has no `{found}`: {UNSUPPORTED_IMPORTS[module, name]}"
    if root in REJECTED:
        return refusal(root)
    given = {(m, n) for n, m in libraries.imports.items()} | ALLOWED_IMPORTS | lowered_imports(libraries)
    names = {n for m, n in given if m == module} | members_provided(module, libraries)
    if name in names:
        return f"`{found}` is imported as `{name}`, which this program defines itself"
    listed = ", ".join(f"`{n}`" for n in sorted(names))
    return f"typethon has no `{found}`; `{module}` provides {listed}" if names else None


def unknown_member(path: str, libraries: Libraries) -> str:
    module, _, name = path.rpartition(".")
    given = name in members_provided(module, libraries)
    return (None if given else reason_for(module, name, libraries)) or f"`{path}` is not supported here"


def lock_free(node: ast.stmt, errors: Diagnostics) -> Fix | None:
    text = errors.text_at(node)
    others = [top.text for top in errors.tops.values() if top.text != text]
    file = getattr(node, "file", None)
    edits = without_locks(text, others, file)
    errors.covered |= locks_taken(text, file) if edits else set()
    message = "leave out the locks: one thread runs the program, so no other one waits for them"
    return Fix(message, Applicability.UNSAFE, edits) if edits else None


def cast_free(node: ast.stmt, errors: Diagnostics) -> Fix | None:
    text = errors.text_at(node)
    statement, (edits, told) = written_import(node, ast.parse(text)), without_casts(text)
    message = "leave out `cast`: the type written for the variable or the result checks the value"
    if statement is None or not edits:
        return None
    if not told:
        message = "leave out `cast`: it gives the value as it is, and the compiler checks the type where it is used"
    how = Applicability.SAFE if told else Applicability.UNSAFE
    return Fix(message, how, (without_name(statement, CAST), *edits))


def overload_free(node: ast.stmt, errors: Diagnostics) -> Fix | None:
    text = errors.text_at(node)
    statement, edits = written_import(node, ast.parse(text)), without_overloads(text)
    if statement is None or not edits:
        return None
    message = "take out the `@overload` lines: Python runs, and typethon checks, the one function below them"
    return Fix(message, Applicability.SAFE, (without_name(statement, OVERLOAD), *edits))


def edit_for(node: ast.stmt, refused: Imported, errors: Diagnostics) -> Fix | None:
    if refused.module == TRACEBACK:
        return without_tracebacks(errors.text_at(node))
    if refused.module == THREADING:
        return lock_free(node, errors)
    free = TYPING_FREE.get(refused.name) if refused.module == "typing" else None
    return None if free is None else free(node, errors)


TYPING_FREE = {CAST: cast_free, OVERLOAD: overload_free}


def package_advice(module: str, errors: Diagnostics) -> str:
    if errors.served:
        return (
            f"a web program is its own executable without Python in it: write the part of `{module}` that it needs in "
            f"typethon, or keep the routes that call `{module}` in an app that Python serves"
        )
    name = errors.entry()
    return (
        f"build this file as a module with `typethon build --module {name}.py` and start it from Python with "
        f"`python -c 'import {name}; {name}.main()'`"
    )


def package_import(node: ast.Import | ast.ImportFrom, errors: Diagnostics) -> CompileError:
    module = imported_by(node)[0].module
    root = module.partition(".")[0]
    if root in REJECTED:
        return error_at(node, Code.UNRESOLVED_IMPORT, refusal(root))
    message = f"`{module}` is a Python package, which a native executable cannot call"
    return error_at(node, Code.UNRESOLVED_IMPORT, message, help_only(package_advice(module, errors)))


def unavailable_import(node: ast.Import | ast.ImportFrom, errors: Diagnostics, libraries: Libraries) -> CompileError:
    if PACKAGE in vars(node):
        return package_import(node, errors)
    listed = provided_modules(libraries)
    left = [i for i in imported_by(node) if not provided_plainly(i, libraries)]
    refused = next((i for i in left if i.module not in listed), left[0])
    if refused.aliased and refused.module in listed:
        return renamed_import(node, refused.alias)
    text = errors.text_at(node)
    moved = moved_name(node, refused, text, libraries) or misplaced_name(node, refused, text)
    if moved is not None:
        return moved
    module, name = "" if refused.whole else refused.module, refused.name
    reason = reason_for(module, name, libraries)
    if reason is not None:
        fix = edit_for(node, refused, errors)
        return error_at(node, Code.UNRESOLVED_IMPORT, reason, fix)
    if module in listed:
        return error_at(node, Code.UNRESOLVED_IMPORT, f"typethon has no `{module}.{name}`")
    return error_at(node, Code.UNRESOLVED_IMPORT, f"typethon has no module `{module or name}`", NO_MODULE)


def nested_imports(tree: ast.Module) -> list[tuple[ast.Import | ast.ImportFrom, list[ast.stmt]]]:
    parts = [getattr(n, name, None) for n in walk(tree) if n is not tree for name in ("body", "orelse", "finalbody")]
    bodies = [part for part in parts if isinstance(part, list)]
    return [(s, body) for body in bodies for s in body if isinstance(s, ast.Import | ast.ImportFrom)]


def stands_alone(node: ast.stmt, body: list[ast.stmt]) -> bool:
    first, last = node.lineno, node.end_lineno or node.lineno
    return not any(
        s is not node and vars(s).get(GUARD) is not node and s.lineno <= last and (s.end_lineno or s.lineno) >= first
        for s in body
    )


Meaning = tuple[str, str, bool]


def whole_meaning(module: str, given: str) -> Meaning:
    root = given.partition(".")[0]
    return (root, root if given == module else module, True)


def meaning_of(i: Imported) -> Meaning:
    return whole_meaning(i.module, i.path) if i.whole else (i.local, i.name, False)


def meanings_at_top(tops: Iterable[FileTop]) -> set[Meaning]:
    given = {whole_meaning(module, local) for top in tops for module, local in top.modules}
    return given | {(local, name, False) for top in tops for _, name, local in top.names}


def is_standard(i: Imported) -> bool:
    return i.absolute and i.module.partition(".")[0] in sys.stdlib_module_names


def written_need(i: Imported) -> tuple[str, str]:
    renamed = f" as {i.alias.asname}" if i.aliased else ""
    source = "." * i.level + i.module
    return (f"{source}{renamed}", "") if i.whole else (source, f"{i.name}{renamed}")


FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)


def builtins_read(nodes: list[ast.AST]) -> set[str]:
    given: dict[str, set[ast.AST]] = defaultdict(set)
    for function in (n for n in nodes if isinstance(n, FUNCTIONS)):
        for n in own_nodes(function):
            for i in imported_by(n):
                given[i.local].update(walk(function))
    read = [n for n in nodes if isinstance(n, ast.Name) and n.id in vars(builtins) and not inside_library(n)]
    return {n.id for n in read if n not in given[n.id]}


def hidden_builtin(i: Imported) -> Fix:
    whole = f"`import {i.module}` at the top of the file and `{i.module}.{i.name}` here"
    return help_only(f"write {whole}, as other code of the file reads the builtin `{i.local}`")


def file_of(node: ast.AST) -> int:
    return vars(node).get("file", -1)


def taken_by_file(tree: ast.Module) -> dict[int, set[str]]:
    bodies: dict[int, list[ast.stmt]] = defaultdict(list)
    for node in tree.body:
        bodies[file_of(node)].append(node)
    files = {file: ast.Module(body, []) for file, body in bodies.items()}
    return {file: defined_names(part) | names_inside(part) for file, part in files.items()}


@dataclass(frozen=True)
class Surroundings:
    known: set[str]
    taken: dict[int, set[str]]
    elsewhere: set[str]
    imports: set[Meaning]
    tried: set[ast.AST]
    folders: dict[int, list[Path]]

    def in_project(self, i: Imported) -> bool:
        root = i.module.partition(".")[0]
        above = self.folders.get(file_of(i.statement), [])
        return not i.absolute or any((folder / f"{root}.py").is_file() or (folder / root).is_dir() for folder in above)

    def is_known(self, i: Imported) -> bool:
        return i.module in self.known or self.in_project(i)

    def stays_tried(self, i: Imported) -> bool:
        return i.statement in self.tried and not is_standard(i) and not self.in_project(i)

    def frees(self, i: Imported) -> bool:
        plain = i.name != "*" and self.is_known(i)
        others = {made for made in self.imports if made[0] == i.local} - {meaning_of(i)}
        taken = self.taken.get(file_of(i.statement), set())
        return plain and i.local not in taken | self.elsewhere and not others

    def moved(self, node: ast.Import | ast.ImportFrom, body: list[ast.stmt]) -> Fix:
        found, message = imported_by(node), "move it to the top of the file"
        hidden = next((i for i in found if i.local in self.elsewhere and i.absolute and not i.whole), None)
        if hidden is not None:
            return hidden_builtin(hidden)
        whole = vars(node).get(GUARD, node)
        if whole is None or any(map(self.stays_tried, found)) or not stands_alone(whole, body):
            return help_only(message)
        if not all(map(self.frees, found)):
            return help_only(message)
        emptied = all(isinstance(s, ast.Import | ast.ImportFrom) for s in body)
        edit = replaced(whole, "pass") if emptied else deleted_lines(whole)
        standard = all(map(is_standard, found)) and node not in self.tried
        needs = tuple(map(written_need, found))
        return Fix(message, Applicability.SAFE if standard else Applicability.UNSAFE, (edit,), needs)


def validate_nested_imports(tree: ast.Module, libraries: Libraries, errors: Diagnostics) -> None:
    nested = nested_imports(tree)
    if not nested:
        return
    nodes = list(walk(tree))
    tried = {n for t in nodes if isinstance(t, ast.Try | ast.TryStar) for n in walk(t)}
    imports = {meaning_of(i) for n in nodes for i in imported_by(n)} | meanings_at_top([*errors.tops.values()])
    folders = {file: [*Path(top.path).resolve().parents][:3] for file, top in errors.tops.items() if top.path}
    around = Surroundings(
        provided_modules(libraries),
        taken_by_file(tree),
        builtins_read(nodes),
        imports,
        tried,
        folders,
    )
    for node, body in nested:
        traced = any(map(is_traceback, imported_by(node)))
        with errors.within():
            if traced and without_tracebacks(errors.text_at(node)) is not None:
                raise unavailable_import(node, errors, libraries)
            raise error_at(node, Code.INVALID_IMPORT, NESTED_IMPORT, around.moved(node, body))


def untyped_error(node: ast.AST, name: str, code: Code) -> CompileError:
    message = f"`{name}` stands for every type, and typethon types each value strictly"
    fix = Fix(UNTYPED_ADVICE, Applicability.UNSAFE, (replaced(node, "Any"),), needs=(("typing", "Any"),))
    return error_at(node, code, message, fix if name == "object" else help_only(UNTYPED_ADVICE))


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
    if not isinstance(node, ast.ImportFrom):
        return False
    return all(provided_plainly(i, libraries) for i in imported_by(node)) or from_library(node)


def from_library(node: ast.ImportFrom) -> bool:
    return inside_library(node) and node.module == "collections.abc"


REFUSED_BUILTINS = {
    "iter": (
        "`iter` makes an iterator that borrows its value, so it is kept in a variable or read where it is written",
        "write `it = iter(xs)` as a statement of its own, then `next(it)` or `for x in it`",
    ),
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
    "hasattr": (
        "`hasattr` is not supported: the fields of an object are known when the program compiles",
        "test the class with `isinstance`, or give the field a value that says it is missing, as `None`",
    ),
    "getattr": (
        "`getattr` is not supported: the fields of an object are known when the program compiles",
        "write `x.name`, or keep the values in a dict and read `d[name]`",
    ),
    "setattr": (
        "`setattr` is not supported: the fields of an object are known when the program compiles",
        "write `x.name = value`, or keep the values in a dict and write `d[name] = value`",
    ),
    "delattr": ("`delattr` is not supported: an object keeps all its fields", "set the field to `None`"),
    "dir": ("`dir` is not supported: objects hold no dict of attributes", "write the names out"),
    "object": (
        "`object` is not supported as a value: a mark such as `MISSING = object()` has no type a signature could name",
        'write the mark as `class Mark(Enum):` with the member `MISSING = "missing"`, take `T | Mark = Mark.MISSING` '
        "and test `isinstance(x, Mark)`, or use `None` as the mark",
    ),
    "__file__": (
        "`__file__` is the path of a source file, which an installed extension module no longer has",
        "take the path as a parameter",
    ),
    "vars": ("`vars` is not supported: objects hold no dict of attributes", "read the fields by name"),
    "globals": ("`globals` is not supported: names are resolved when the program compiles", "use the name itself"),
    "locals": ("`locals` is not supported: names are resolved when the program compiles", "use the name itself"),
    "eval": ("`eval` is not supported: the program is compiled before it runs", "write the expression in the program"),
    "exec": ("`exec` is not supported: the program is compiled before it runs", "write the code in the program"),
    "compile": ("`compile` is not supported: the program is compiled before it runs", "write the code in the program"),
}
