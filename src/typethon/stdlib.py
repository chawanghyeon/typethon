import ast
import copy
import sys
from collections.abc import Callable, Collection, Iterable
from dataclasses import dataclass, field
from functools import cache
from importlib.resources import files

from typethon.astutil import (
    NameMap,
    assigned_target,
    attributes_in,
    called,
    hide_locals,
    is_literal,
    is_store,
    loaded,
    loads_from,
    placed,
    subscripts,
)
from typethon.class_shape import members
from typethon.codes import Code
from typethon.errors import LIBRARY_LINE, CompileError, Diagnostics, error_at, help_only, span_of
from typethon.fs import PATH_HIDDEN
from typethon.imports import UNSUPPORTED_IMPORTS, renamed_import
from typethon.natives import MADE
from typethon.stdlib_forms import (
    CLONE,
    CONTAINERS,
    HEADS,
    LIBRARY_HEADS,
    LOCATED,
    cache_problem,
    cached_function,
    getter_lambda,
    has_keyword,
    partial_lambda,
    plain_parameters,
    repeated_inputs,
    specialized,
)

Key = tuple[str, str]


def gives_items(call: ast.Call) -> bool:
    first = call.args[0] if call.args else None
    if isinstance(first, ast.List) and not first.elts:
        call.keywords += [placed(ast.keyword("maxlen", limit), limit) for limit in call.args[1:]]
        call.args = []
    return bool(call.args)


MODULES = (
    "string",
    "itertools",
    "bisect",
    "heapq",
    "operator",
    "functools",
    "statistics",
    "collections",
    "textwrap",
    "pathlib",
    "csv",
    "tempfile",
    "shutil",
    "calendar",
)
VIRTUAL = {
    "operator": ("itemgetter", "attrgetter"),
    "collections": ("defaultdict",),
    "functools": ("cache", "lru_cache", "partial"),
}
SINCE = {("itertools", "batched"): (3, 12)}
QUALIFIER = "__"
BUILTIN_HEADS = ("int", "float", "str", "bool", "list", "set", "dict")
SCALARS = ("int", "float", "str", "bool")
TEMPLATE = {"defaultdict", "made", "FACTORY"}
GETTER_ITEM = ("operator", "item")
CACHE = ("functools", "cache")
LRU_CACHE = ("functools", "lru_cache")
PARTIAL = ("functools", "partial")
DEFAULTDICT = ("collections", "defaultdict")
CHAIN = ("itertools", "chain")
MOST_CHAINED = 4
CHAINED = "`chain` takes up to four inputs; give more as one list to `chain.from_iterable([...])`"
PRODUCT = ("itertools", "product")
FORMS: dict[Key, str] = {
    ("operator", "itemgetter"): "as a call such as `key=itemgetter(1)`, which becomes a lambda",
    ("operator", "attrgetter"): "as a call such as `key=attrgetter('x')`, which becomes a lambda",
    CACHE: "as the decorator `@cache` of a function at the top of the module",
    LRU_CACHE: "as the decorator `@lru_cache` of a function at the top of the module",
    PARTIAL: "as a call such as `partial(f, 1)` of a function of this module, which becomes a lambda",
    DEFAULTDICT: "as `defaultdict(list)` and in an annotation such as `defaultdict[str, list[int]]`",
}
MISSING: dict[Key, str] = {
    ("collections", "namedtuple"): "a function that makes a class from field names, and typethon needs the type of "
    "each field; write `class Point(NamedTuple)` with `from typing import NamedTuple`",
}
SEARCHES = ("bisect", "bisect_left", "bisect_right", "insort", "insort_left", "insort_right")
Variants = tuple[tuple[str, Callable[[ast.Call], bool]], ...]


def keyed(call: ast.Call) -> bool:
    return has_keyword(call, "key") or len(call.args) + len(call.keywords) == 3


def keyed_search(call: ast.Call) -> bool:
    return has_keyword(call, "key")


OVERLOADS: dict[Key, Variants] = {
    ("itertools", "islice"): (("islice_range", lambda c: len(c.args) >= 3),),
    ("itertools", "accumulate"): (("accumulate_sum", lambda c: len(c.args) + len(c.keywords) == 1),),
    ("itertools", "zip_longest"): (
        ("zip_longest_three", lambda c: len(c.args) == 3 and has_keyword(c, "fillvalue")),
        ("zip_longest_three_none", lambda c: len(c.args) == 3),
        ("zip_longest_none", lambda c: not has_keyword(c, "fillvalue")),
    ),
    ("itertools", "chain"): (
        ("chain_three", lambda c: len(c.args) == 3),
        ("chain_four", lambda c: len(c.args) == 4),
    ),
    ("itertools", "groupby"): (("groupby_values", lambda c: len(c.args) + len(c.keywords) == 1),),
    ("itertools", "product"): (("product_three", lambda c: len(c.args) == 3),),
    ("collections", "deque"): (("deque__of", gives_items),),
    ("collections", "OrderedDict"): (("OrderedDict__of", gives_items),),
    ("functools", "reduce"): (("reduce_with_initial", lambda c: len(c.args) + len(c.keywords) == 3),),
    ("heapq", "nsmallest"): (("nsmallest_key", keyed),),
    ("heapq", "nlargest"): (("nlargest_key", keyed),),
    **{("bisect", name): ((f"{name}_key", keyed_search),) for name in SEARCHES},
}
VARIANTS = {variant: key[1] for key, variants in OVERLOADS.items() for variant, _ in variants}
FACTORIES = "int, float, str, bool, list[T], set[T], dict[K, V], deque[T], Counter[T] or OrderedDict[K, V]"
LRU_SIZE = 128
UNFIT = 0
CACHE_ADVICE = {
    CACHE: "write `@cache` without a call",
    LRU_CACHE: "write `@lru_cache` or `@lru_cache(maxsize=n)` with `n` a literal above 0, or `None`",
}


@dataclass(frozen=True)
class Source:
    imports: tuple[ast.stmt, ...]
    defs: dict[str, ast.stmt]
    exports: tuple[str, ...]


@dataclass
class Imports:
    modules: dict[str, str] = field(default_factory=dict)
    names: dict[str, Key] = field(default_factory=dict)
    statements: list[tuple[ast.stmt, str]] = field(default_factory=list)

    def module_of(self, stmt: ast.stmt) -> str | None:
        return next((module for found, module in self.statements if found is stmt), None)

    def first(self, module: str) -> ast.stmt:
        return next(stmt for stmt, name in self.statements if name == module)


def defined_name(stmt: ast.stmt) -> str | None:
    if isinstance(stmt, ast.FunctionDef | ast.ClassDef):
        return stmt.name
    target = assigned_target(stmt) if isinstance(stmt, ast.Assign | ast.AnnAssign) else None
    return target.id if isinstance(target, ast.Name) else None


def is_future(stmt: ast.stmt) -> bool:
    return isinstance(stmt, ast.ImportFrom) and stmt.module == "__future__"


def versioned(stmt: ast.stmt) -> None:
    if defined_name(stmt) == "ORDERED_DICT_REPR" and isinstance(stmt, ast.AnnAssign):
        stmt.value = placed(ast.Constant(int(sys.version_info >= (3, 12))), stmt)


@cache
def read(module: str) -> Source:
    tree = ast.parse(files("typethon").joinpath("library", f"{module}.py").read_text())
    imports: list[ast.stmt] = []
    defs: dict[str, ast.stmt] = {}
    exports: tuple[str, ...] = ()
    for stmt in tree.body:
        name = defined_name(stmt)
        versioned(stmt)
        if isinstance(stmt, ast.Import | ast.ImportFrom):
            imports += [] if is_future(stmt) else [stmt]
        elif isinstance(stmt, ast.Assign) and name == "__all__":
            exports = tuple(ast.literal_eval(stmt.value))
        elif name is not None:
            defs[name] = stmt
    return Source(tuple(imports), defs, exports)


def provided(module: str) -> tuple[str, ...]:
    named = [n for n in read(module).exports if QUALIFIER not in n and SINCE.get((module, n), (0,)) <= sys.version_info]
    return (*named, *VIRTUAL.get(module, ()))


def qualified(module: str) -> tuple[str, ...]:
    return tuple(name for name in read(module).exports if QUALIFIER in name)


def display(name: str) -> str:
    base = VARIANTS.get(name, name)
    return "defaultdict" if base.startswith(CLONE) else base.replace(QUALIFIER, ".")


def not_provided(node: ast.AST, key: Key) -> CompileError:
    module, name = key
    if key in UNSUPPORTED_IMPORTS:
        return error_at(node, Code.UNRESOLVED_IMPORT, f"typethon has no `{module}.{name}`: {UNSUPPORTED_IMPORTS[key]}")
    if key in MISSING:
        return error_at(node, Code.UNRESOLVED_IMPORT, f"`{module}.{name}` is {MISSING[key]}")
    names = ", ".join(f"`{n}`" for n in sorted(provided(module)))
    return error_at(node, Code.UNRESOLVED_IMPORT, f"typethon's `{module}` has no `{name}`; it provides {names}")


def from_import(stmt: ast.ImportFrom, module: str, found: Imports) -> list[CompileError]:
    problems: list[CompileError] = []
    for alias in stmt.names:
        if alias.asname is not None:
            problems.append(renamed_import(stmt, alias))
        elif alias.name not in provided(module):
            problems.append(not_provided(stmt, (module, alias.name)))
        else:
            found.names[alias.name] = (module, alias.name)
    return problems


def plain_import(stmt: ast.Import, found: Imports) -> list[CompileError]:
    if len(stmt.names) != 1:
        return [error_at(stmt, Code.INVALID_IMPORT, "import each typethon library module in a statement of its own")]
    alias = stmt.names[0]
    if alias.asname is not None:
        return [renamed_import(stmt, alias)]
    found.modules[alias.name] = alias.name
    return []


def collect_imports(tree: ast.Module, problems: list[CompileError]) -> Imports:
    found = Imports()
    for stmt in tree.body:
        if loads_from(stmt, MODULES):
            found.statements.append((stmt, str(stmt.module)))
            problems += from_import(stmt, str(stmt.module), found)
        elif isinstance(stmt, ast.Import) and any(a.name in MODULES for a in stmt.names):
            found.statements.append((stmt, stmt.names[0].name))
            problems += plain_import(stmt, found)
    return found


def bindings(tree: ast.Module) -> dict[str, ast.AST]:
    found: dict[str, ast.AST] = {}
    for node in ast.walk(tree):
        if is_store(node):
            found.setdefault(node.id, node)
        elif isinstance(node, ast.arg):
            found.setdefault(node.arg, node)
        elif isinstance(node, ast.FunctionDef | ast.ClassDef):
            found.setdefault(node.name, node)
        elif isinstance(node, ast.ExceptHandler) and node.name:
            found.setdefault(node.name, node)
    return found


def identifiers(tree: ast.Module) -> set[str]:
    found = set(bindings(tree))
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            found.add(node.id)
        elif isinstance(node, ast.alias):
            found.add(node.asname or node.name)
    return found


def redefined(tree: ast.Module, imports: Imports) -> list[CompileError]:
    bound = bindings(tree)
    problems = []
    for alias in [*imports.modules, *imports.names]:
        if alias in bound:
            message = f"`{alias}` is imported from the typethon library and cannot be defined again"
            problems.append(error_at(bound[alias], Code.NAME_CONFLICT, message, help_only("choose another name")))
    return problems


class Names:
    def __init__(self, tree: ast.Module) -> None:
        self.taken = identifiers(tree)
        self.parts = attributes_in(tree) | set(PATH_HIDDEN)
        self.internal: dict[Key, str] = {}
        self.written: dict[str, str] = {}

    def __call__(self, key: Key, shown: str | None = None) -> str:
        if key not in self.internal:
            name = f"_{key[0]}_{key[1]}"
            while name in self.taken:
                name += "_"
            self.taken.add(name)
            self.internal[key] = name
            self.written[name] = shown or display(key[1])
        return self.internal[key]

    def shown(self) -> dict[str, str]:
        return self.written


class Renamer(NameMap):
    nested = 0

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.FunctionDef:
        if not self.nested:
            self.rename(node)
        self.generic_visit(node)
        return node

    def rename(self, node: ast.FunctionDef | ast.ClassDef) -> None:
        node.name = self.names.get(node.name, node.name)

    def visit_ClassDef(self, node: ast.ClassDef) -> ast.ClassDef:
        self.rename(node)
        self.nested += 1
        self.generic_visit(node)
        self.nested -= 1
        return node

    def visit_Call(self, node: ast.Call) -> ast.Call:
        self.generic_visit(node)
        first = node.args[0] if node.args else None
        if (
            isinstance(node.func, ast.Name)
            and node.func.id in ("TypeVar", "NewType")
            and isinstance(first, ast.Constant)
        ):
            first.value = self.names.get(str(first.value), first.value)
        return node


def closure(source: Source, names: Iterable[str], parts: Collection[str] = ()) -> set[str]:
    keep: set[str] = set()
    work = list(names)
    while work:
        name = work.pop()
        if name not in keep:
            keep.add(name)
            work += [n.id for n in ast.walk(source.defs[name]) if isinstance(n, ast.Name) and n.id in source.defs]
            work += [f"{name}{QUALIFIER}{part}" for part in parts if f"{name}{QUALIFIER}{part}" in source.defs]
    return keep


def moved_into_library(node: ast.AST) -> None:
    for part in ast.walk(node):
        if isinstance(part, LOCATED):
            part.lineno -= LIBRARY_LINE
            if part.end_lineno is not None:
                part.end_lineno -= LIBRARY_LINE


def cloned_heads(used: set[str]) -> set[str]:
    return {name[len(CLONE) :] for name in used if name.startswith(CLONE)}


def kept_definitions(source: Source, used: set[str], parts: Collection[str]) -> set[str]:
    heads = cloned_heads(used)
    keep = closure(source, [name for name in used if not name.startswith(CLONE)], parts)
    if not heads:
        return keep
    needed = ["defaultdict", *(h for h in heads if h in LIBRARY_HEADS)]
    needed += ["W"] if any(HEADS[h][0] == 2 for h in heads) else []
    return keep | (closure(source, needed) - TEMPLATE)


def chosen_definitions(source: Source, keep: set[str], heads: set[str]) -> list[ast.stmt]:
    chosen: list[ast.stmt] = []
    for name, stmt in source.defs.items():
        if name in keep:
            chosen.append(stmt)
        if name == "defaultdict" and isinstance(stmt, ast.ClassDef):
            chosen += [specialized(stmt, head, CLONE + head) for head in sorted(heads)]
    return chosen


def library_statements(module: str, used: set[str], names: Names) -> list[ast.stmt]:
    source = read(module)
    keep, heads = kept_definitions(source, used, names.parts), cloned_heads(used)
    renames = {name: names((module, name)) for name in keep}
    renames |= {CLONE + head: names((module, CLONE + head)) for head in heads}
    renamer = Renamer(renames)
    out = [renamer.visit(copy.deepcopy(stmt)) for stmt in [*source.imports, *chosen_definitions(source, keep, heads)]]
    for stmt in out:
        hide_locals(stmt)
        moved_into_library(stmt)
    return out


def kept_results(key: Key, call: ast.Call | None) -> int | None:
    given = [] if call is None else [*call.args, *(k.value for k in call.keywords if k.arg in ("maxsize", None))]
    if key == CACHE:
        return None if call is None else UNFIT
    if not given:
        return LRU_SIZE if call is None or not call.keywords else UNFIT
    size = given[0].value if isinstance(given[0], ast.Constant) else UNFIT
    extra = call is not None and len(call.args) + len(call.keywords) != 1
    if extra or not (size is None or (type(size) is int and size > 0)):
        return UNFIT
    return size


class Rewriter(ast.NodeTransformer):
    def __init__(self, imports: Imports, names: Names, tree: ast.Module, executable: bool) -> None:
        self.executable = executable
        self.imports = imports
        self.names = names
        self.functions = members(tree)
        self.problems: list[CompileError] = []
        self.used: dict[str, set[str]] = {}

    def target(self, e: ast.expr) -> Key | None:
        if isinstance(e, ast.Name):
            return self.imports.names.get(e.id)
        if isinstance(e, ast.Attribute) and isinstance(e.value, ast.Name) and e.value.id in self.imports.modules:
            return (self.imports.modules[e.value.id], e.attr)
        return None

    def module(self, body: list[ast.stmt]) -> list[ast.stmt]:
        out: list[ast.stmt] = []
        for stmt in body:
            if self.imports.module_of(stmt) is not None:
                out.append(stmt)
            elif isinstance(stmt, ast.FunctionDef) and stmt.decorator_list:
                out += [self.statement(s) for s in self.cached(stmt)]
            else:
                out.append(self.statement(stmt))
        return out

    def statement(self, stmt: ast.stmt) -> ast.stmt:
        made = self.visit(stmt)
        assert isinstance(made, ast.stmt)
        return made

    def cache_decorator(self, deco: ast.expr) -> tuple[int | None] | None:
        call = deco if isinstance(deco, ast.Call) else None
        key = self.target(call.func if call is not None else deco)
        if key not in (CACHE, LRU_CACHE):
            return None
        size = kept_results(key, call)
        if size == UNFIT:
            text = f"typethon keeps the results of `{key[1]}` in a table of a known size: {CACHE_ADVICE[key]}"
            self.problems.append(error_at(deco, Code.UNSUPPORTED_SYNTAX, text))
        return (size,)

    def cached(self, stmt: ast.FunctionDef) -> list[ast.stmt]:
        found = [size for d in stmt.decorator_list if (size := self.cache_decorator(d)) is not None]
        if not found:
            return [stmt]
        reason = "has no other decorator" if len(stmt.decorator_list) != 1 else cache_problem(stmt, self.executable)
        if reason is not None:
            self.problems.append(error_at(stmt, Code.UNSUPPORTED_SYNTAX, f"a cached function {reason}"))
        if reason is not None or found[0][0] == UNFIT:
            stmt.decorator_list = []
            return [stmt]
        memo = (
            self.names(("functools", f"memo_{stmt.name}"), stmt.name) if stmt.args.args else f"{MADE}once_{stmt.name}"
        )
        body = self.names(("functools", f"body_{stmt.name}"), stmt.name)
        return cached_function(stmt, memo, body, found[0][0])

    def visit_Name(self, node: ast.Name) -> ast.expr:
        key = self.target(node)
        if node.id in self.imports.modules:
            self.problems.append(
                error_at(
                    node, Code.UNRESOLVED_REFERENCE, f"`{node.id}` is a module; name what it holds, `{node.id}.NAME`"
                )
            )
        elif key is not None:
            return self.replacement(node, key)
        return node

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        inner = self.target(node.value)
        if inner is not None and f"{inner[1]}{QUALIFIER}{node.attr}" in qualified(inner[0]):
            return self.replacement(node, (inner[0], f"{inner[1]}{QUALIFIER}{node.attr}"))
        key = self.target(node)
        if key is not None and key[1] in provided(key[0]):
            return self.replacement(node, key)
        if key is not None:
            self.problems.append(not_provided(node, key))
            return node
        self.generic_visit(node)
        return node

    def visit_Subscript(self, node: ast.Subscript) -> ast.expr:
        if self.target(node.value) == DEFAULTDICT:
            return self.defaulted_type(node)
        self.generic_visit(node)
        return node

    def visit_Call(self, node: ast.Call) -> ast.expr:
        key = self.target(node.func)
        if key is not None and key[0] == "operator" and key in FORMS:
            return self.getter(node, key[1])
        if key == PARTIAL:
            return self.partial(node)
        if key == DEFAULTDICT:
            return self.defaulted(node)
        expanded = self.expanded(node, key) if key in (CHAIN, PRODUCT) else None
        if expanded is not None:
            return expanded
        if key in OVERLOADS:
            return self.overloaded(node, key)
        self.generic_visit(node)
        return node

    def expanded(self, node: ast.Call, key: Key | None) -> ast.expr | None:
        if key == CHAIN and len(node.args) > MOST_CHAINED:
            return self.refused(node, CHAINED)
        found = repeated_inputs(node) if key == PRODUCT else None
        if isinstance(found, str):
            return self.refused(node, found)
        if found is None:
            return None
        node.args, node.keywords = found, []
        return self.overloaded(node, PRODUCT)

    def refused(self, node: ast.expr, text: str) -> ast.expr:
        self.problems.append(error_at(node, Code.UNSUPPORTED_SYNTAX, text))
        return node

    def replacement(self, node: ast.expr, key: Key) -> ast.expr:
        module, name = key
        if key in FORMS:
            return self.refused(node, f"`{name}` works only {FORMS[key]}")
        self.used.setdefault(module, set()).add(name)
        return loaded(self.names(key), node)

    def getter(self, node: ast.Call, name: str) -> ast.expr:
        made = getter_lambda(node, name, self.names(GETTER_ITEM))
        if made is None:
            text = f"`{name}` takes literal {'item numbers or keys' if name == 'itemgetter' else 'attribute names'}"
            return self.refused(node, text)
        return made

    def partial(self, node: ast.Call) -> ast.expr:
        function = node.args[0] if node.args else None
        target = self.functions.get(function.id) if isinstance(function, ast.Name) else None
        bound = node.args[1:]
        fits = target is not None and plain_parameters(target) and len(bound) <= len(target.args.args)
        if function is None or target is None or node.keywords or not fits or not all(map(is_literal, bound)):
            text = "`partial` takes a function of this module, and literal values for its first parameters"
            return self.refused(node, text)
        left = len(target.args.args) - len(bound)
        params = [self.names(("functools", f"partial{i}"), "partial") for i in range(left)]
        return partial_lambda(node, function, bound, params)

    def clone(self, head: str) -> str:
        self.used.setdefault("collections", set()).add(CLONE + head)
        return self.names(("collections", CLONE + head))

    def head_of(self, e: ast.expr) -> str | None:
        if isinstance(e, ast.Name) and e.id in BUILTIN_HEADS and e.id not in self.imports.names:
            return e.id
        key = self.target(e)
        return key[1] if key is not None and key[0] == "collections" and key[1] in LIBRARY_HEADS else None

    def defaulted(self, node: ast.Call) -> ast.expr:
        head = self.head_of(node.args[0]) if len(node.args) == 1 and not node.keywords else None
        if head is None:
            text = "`defaultdict` takes one factory: " + FACTORIES
            return self.refused(node, text)
        return called(self.clone(head), [], node)

    def value_head(self, value: ast.expr | None) -> tuple[str | None, list[ast.expr]]:
        if isinstance(value, ast.Name):
            head = self.head_of(value)
            return (head, []) if head in SCALARS else (None, [])
        if isinstance(value, ast.Subscript):
            head = self.head_of(value.value)
            args = subscripts(value)
            if head in CONTAINERS and len(args) == HEADS[head][0]:
                return head, args
        return None, []

    def defaulted_type(self, node: ast.Subscript) -> ast.expr:
        parts = node.slice.elts if isinstance(node.slice, ast.Tuple) else []
        head, args = self.value_head(parts[1] if len(parts) == 2 else None)
        if head is None:
            text = "`defaultdict[K, V]` takes a value type `V` that is one of " + FACTORIES
            return self.refused(node, text)
        inner = [self.visit(p) for p in [parts[0], *args]]
        elts = [e for e in inner if isinstance(e, ast.expr)]
        made = placed(ast.Tuple(elts, ast.Load()), node)
        return placed(ast.Subscript(loaded(self.clone(head), node), made, ast.Load()), node)

    def overloaded(self, node: ast.Call, key: Key) -> ast.expr:
        variant = next((name for name, wanted in OVERLOADS[key] if wanted(node)), key[1])
        node.args = [a for a in map(self.visit, node.args) if isinstance(a, ast.expr)]
        node.keywords = [k for k in map(self.visit, node.keywords) if isinstance(k, ast.keyword)]
        node.func = self.replacement(node.func, (key[0], variant))
        return node


def include_library(tree: ast.Module, errors: Diagnostics, executable: bool = True) -> None:
    problems: list[CompileError] = []
    imports = collect_imports(tree, problems)
    if not imports.statements:
        return
    problems += redefined(tree, imports)
    names = Names(tree)
    rewriter = Rewriter(imports, names, tree, executable)
    body = rewriter.module(tree.body)
    problems += rewriter.problems
    if problems:
        raise CompileError(*(d for p in problems for d in p.diagnostics))
    tree.body = splice(body, imports, rewriter.used, names)
    errors.shown.update(names.shown())
    errors.library_at = span_of(imports.statements[0][0])


def distinct_imports(statements: list[ast.stmt], seen: set[tuple[str | None, str]]) -> list[ast.stmt]:
    out: list[ast.stmt] = []
    for stmt in statements:
        if isinstance(stmt, ast.Import | ast.ImportFrom):
            module = stmt.module if isinstance(stmt, ast.ImportFrom) else None
            stmt.names = [a for a in stmt.names if (module, a.name) not in seen]
            seen |= {(module, a.name) for a in stmt.names}
            if not stmt.names:
                continue
        out.append(stmt)
    return out


def splice(body: list[ast.stmt], imports: Imports, used: dict[str, set[str]], names: Names) -> list[ast.stmt]:
    library = {m: library_statements(m, used[m], names) for m in MODULES if used.get(m)}
    placed_at = {id(imports.first(m)): library[m] for m in library}
    out: list[ast.stmt] = []
    seen: set[tuple[str | None, str]] = set()
    for stmt in body:
        if imports.module_of(stmt) is None:
            out.append(stmt)
        else:
            out += distinct_imports(placed_at.get(id(stmt), []), seen)
    return out
