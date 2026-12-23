import ast
import gzip
import inspect
import platform
import sys
from collections.abc import Callable, Collection, Iterable
from dataclasses import dataclass, field
from functools import cache
from importlib.resources import files

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import LIBRARY_LINE, CompileError, Diagnostics, Fix, error_at, help_only, span_of
from typethon.middle.library import QUALIFIER, Libraries, internal_name
from typethon.middle.natives import MADE, renamed
from typethon.middle.version import PYTHON
from typethon.stdlib.factories import FactoryRewriter
from typethon.stdlib.forms import (
    CLONE,
    DEFAULTDICT,
    LIBRARY_HEADS,
    LOCATED,
    REPEATED,
    VALUE_VARS,
    Factory,
    Key,
    cache_problem,
    cached_function,
    chain_arguments,
    counter_arguments,
    getter_lambda,
    guessed_return,
    has_keyword,
    is_text_mode,
    namedtuple_fix,
    partial_lambda,
    plain_parameters,
    repeated_product,
    specialized,
)
from typethon.syntax.astutil import (
    assigned_call,
    assigned_name,
    attributes_in,
    call_args,
    called_method,
    is_false,
    is_literal,
    is_none,
    is_store,
    loaded,
    loads_from,
    placed,
    read_names,
    untaken,
    visit_arguments,
)
from typethon.syntax.import_forms import local_name
from typethon.syntax.scopes import NameMap, hide_locals
from typethon.syntax.walk import copied, walk
from typethon.validate.class_shape import members
from typethon.validate.imports import UNSUPPORTED_IMPORTS


def gives_items(call: ast.Call) -> bool:
    first = call.args[0] if call.args else None
    if isinstance(first, ast.List) and not first.elts:
        call.keywords += [placed(ast.keyword("maxlen", limit), limit) for limit in call.args[1:]]
        call.args = []
    return bool(call.args)


def sequences_given(call: ast.Call) -> bool:
    given = [k.value for k in call.keywords if k.arg == "doseq"] + call.args[1:2]
    return not all(map(is_false, given))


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
    "io",
    "fnmatch",
    "glob",
    "getpass",
    "platform",
    "zlib",
    "gzip",
    "subprocess",
    "tomllib",
    "configparser",
    "urllib.parse",
)
VIRTUAL = {
    "operator": ("itemgetter", "attrgetter"),
    "collections": ("defaultdict",),
    "functools": ("cache", "lru_cache", "partial"),
    "tomllib": ("load",),
}
SINCE = {("itertools", "batched"): (3, 12)}
SIBLINGS = ("__mapping", "__same")
TEMPLATE = {"defaultdict", "made", "FACTORY"}
GETTER_ITEM = ("operator", "item")
CACHE = ("functools", "cache")
LRU_CACHE = ("functools", "lru_cache")
PARTIAL = ("functools", "partial")
TOML_LOADS, TOML_LOAD = ("tomllib", "loads"), ("tomllib", "load")
PARSERS = (("configparser", "ConfigParser"), ("configparser", "RawConfigParser"))
INTERPOLATION = "a parser expands `%(name)s`, or nothing with `interpolation=None`"
EXPANDS = "leave `interpolation` out, or write `interpolation=None`"
CHAIN = ("itertools", "chain")
MOST_CHAINED = 4
CHAINED = "`chain` takes up to four inputs; give more as one list to `chain.from_iterable([...])`"
PRODUCT = ("itertools", "product")
REPEATED_ONCE = "`product` repeats one input as `product(xs, repeat=2)` or `product(xs, repeat=3)`"
COUNTER = ("collections", "Counter")
NAMEDTUPLE = ("collections", "namedtuple")
OWNERS = {("gzip", "error"): ("zlib", "error")}
CHAIN_MAP = ("collections", "ChainMap")
FORMS: dict[Key, str] = {
    ("operator", "itemgetter"): "as a call such as `key=itemgetter(1)`, which becomes a lambda",
    ("operator", "attrgetter"): "as a call such as `key=attrgetter('x')`, which becomes a lambda",
    CACHE: "as the decorator `@cache` of a function at the top of the module",
    LRU_CACHE: "as the decorator `@lru_cache` of a function at the top of the module",
    PARTIAL: "as a call such as `partial(f, 1)` of a function of this module, which becomes a lambda",
    DEFAULTDICT: "as `defaultdict(list)` with a factory and in an annotation such as `defaultdict[str, list[int]]`",
    TOML_LOADS: "as a call such as `tomllib.loads(text)`, which gives an `Any` that holds the document",
    TOML_LOAD: 'as a call such as `tomllib.load(f)` of a file opened with `open(path, "rb")`',
}
MISSING: dict[Key, str] = {
    NAMEDTUPLE: "a function that makes a class from field names, and typethon needs the type of "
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
    COUNTER: (("Counter__of", lambda c: bool(c.args)),),
    CHAIN_MAP: (("ChainMap__of", lambda c: bool(c.args)),),
    ("functools", "reduce"): (("reduce_with_initial", lambda c: len(c.args) + len(c.keywords) == 3),),
    ("heapq", "nsmallest"): (("nsmallest_key", keyed),),
    ("heapq", "nlargest"): (("nlargest_key", keyed),),
    **{("bisect", name): ((f"{name}_key", keyed_search),) for name in SEARCHES},
    ("gzip", "compress"): (("compress_plain", lambda c: not has_keyword(c, "mtime")),),
    ("subprocess", "run"): (("run_text", is_text_mode),),
    ("subprocess", "check_output"): (("check_output_text", is_text_mode),),
    ("urllib.parse", "urlencode"): (("urlencode__doseq", sequences_given),),
}
VARIANTS = {
    **{variant: key[1] for key, variants in OVERLOADS.items() for variant, _ in variants},
    **dict.fromkeys(REPEATED.values(), "product"),
}
PREPARED: dict[Key, Callable[[ast.Call], str | None]] = {COUNTER: counter_arguments, CHAIN_MAP: chain_arguments}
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
    return assigned_name(stmt)


def is_future(stmt: ast.stmt) -> bool:
    return isinstance(stmt, ast.ImportFrom) and stmt.module == "__future__"


HOST_VALUES: dict[str, int | str] = {
    "PYTHON": PYTHON,
    "PYTHON_VERSION": platform.python_version(),
    "SYSTEM_BYTE": int(gzip.compress(b"", mtime=0)[9] != 255),
    "STAMPED": int(inspect.signature(gzip.compress).parameters["mtime"].default is None),
}


def versioned(stmt: ast.stmt) -> None:
    name = defined_name(stmt)
    if name in HOST_VALUES and isinstance(stmt, ast.AnnAssign):
        stmt.value = placed(ast.Constant(HOST_VALUES[name]), stmt)


@cache
def read(module: str) -> Source:
    tree = ast.parse(files("typethon").joinpath("library", f"{module}.py").read_text())
    for node in walk(tree):
        renamed(node)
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


def sibling_of(name: str) -> tuple[str, str]:
    suffix = next((s for s in SIBLINGS if name.endswith(s)), "")
    return name.removesuffix(suffix), suffix


def display(name: str) -> str:
    base = VARIANTS.get(sibling_of(name)[0], sibling_of(name)[0])
    return "defaultdict" if base.startswith(CLONE) else base.replace(QUALIFIER, ".")


def not_provided(node: ast.AST, key: Key, fix: Fix | None = None) -> CompileError:
    module, name = key
    if key in UNSUPPORTED_IMPORTS:
        return error_at(node, Code.UNRESOLVED_IMPORT, f"typethon has no `{module}.{name}`: {UNSUPPORTED_IMPORTS[key]}")
    if key in MISSING:
        return error_at(node, Code.UNRESOLVED_IMPORT, f"`{module}.{name}` is {MISSING[key]}", fix)
    names = ", ".join(f"`{n}`" for n in sorted(provided(module)))
    return error_at(node, Code.UNRESOLVED_IMPORT, f"typethon's `{module}` has no `{name}`; it provides {names}")


def from_import(stmt: ast.ImportFrom, module: str, found: Imports, tree: ast.Module) -> list[CompileError]:
    problems: list[CompileError] = []
    for alias in stmt.names:
        if alias.name not in provided(module):
            fix = namedtuple_fix(tree, stmt) if (module, alias.name) == NAMEDTUPLE else None
            problems.append(not_provided(stmt, (module, alias.name), fix))
        else:
            found.names[local_name(alias)] = (module, alias.name)
    return problems


def plain_import(stmt: ast.Import, found: Imports) -> list[CompileError]:
    if len(stmt.names) != 1:
        return [error_at(stmt, Code.INVALID_IMPORT, "import each typethon library module in a statement of its own")]
    found.modules[local_name(stmt.names[0])] = stmt.names[0].name
    return []


def collect_imports(tree: ast.Module, problems: list[CompileError]) -> Imports:
    found = Imports()
    for stmt in tree.body:
        if loads_from(stmt, MODULES):
            found.statements.append((stmt, str(stmt.module)))
            problems += from_import(stmt, str(stmt.module), found, tree)
        elif isinstance(stmt, ast.Import) and any(a.name in MODULES for a in stmt.names):
            found.statements.append((stmt, stmt.names[0].name))
            problems += plain_import(stmt, found)
    return found


def bindings(tree: ast.Module) -> dict[str, ast.AST]:
    found: dict[str, ast.AST] = {}
    for node in walk(tree):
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
    for node in walk(tree):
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
    def __init__(self, tree: ast.Module, parts: frozenset[str]) -> None:
        self.taken = identifiers(tree)
        self.parts = attributes_in(tree) | parts
        self.internal: dict[Key, str] = {}
        self.written: dict[str, str] = {}
        self.factories: dict[str, Factory] = {}

    def __call__(self, key: Key, shown: str | None = None) -> str:
        key = OWNERS.get(key, key)
        base, suffix = sibling_of(key[1])
        if key not in self.internal and suffix:
            self.internal[key] = self((key[0], base)) + suffix
            self.written[self.internal[key]] = shown or display(key[1])
        if key not in self.internal:
            name = untaken(internal_name(*key), self.taken)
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
            work += [n for n in read_names(source.defs[name]) if n in source.defs]
            work += [f"{name}{QUALIFIER}{part}" for part in parts if f"{name}{QUALIFIER}{part}" in source.defs]
            work += [f"{name}{part}" for part in SIBLINGS if f"{name}{part}" in source.defs]
    return keep


def moved_into_library(node: ast.AST) -> None:
    for part in walk(node):
        if isinstance(part, LOCATED):
            part.lineno -= LIBRARY_LINE
            if part.end_lineno is not None:
                part.end_lineno -= LIBRARY_LINE


def cloned_keys(used: set[str]) -> set[str]:
    return {name[len(CLONE) :] for name in used if name.startswith(CLONE)}


def kept_definitions(source: Source, used: set[str], parts: Collection[str], factories: dict[str, Factory]) -> set[str]:
    keys = cloned_keys(used)
    keep = closure(source, [name for name in used if not name.startswith(CLONE)], parts)
    if not keys:
        return keep
    made = [factories[key] for key in keys]
    heads = [f.head for f in made if f.builtin and f.head in LIBRARY_HEADS]
    needed = ["defaultdict", *heads, *VALUE_VARS[1 : max(len(f.free) for f in made)]]
    return keep | (closure(source, needed) - TEMPLATE)


def own_copy(stmt: ast.stmt, renames: dict[str, str]) -> ast.stmt:
    made = Renamer(renames).visit(copied(stmt))
    hide_locals(made)
    return made


def default_dicts(
    template: ast.stmt, clones: dict[str, str], factories: dict[str, Factory], renames: dict[str, str]
) -> list[ast.stmt]:
    plain = own_copy(template, {name: made for name, made in renames.items() if name != VALUE_VARS[0]})
    assert isinstance(plain, ast.ClassDef)
    ordered = sorted(clones, key=lambda k: (not factories[k].builtin, k))
    return [specialized(plain, factories[key], clones[key], renames) for key in ordered]


def library_statements(module: str, used: set[str], names: Names) -> list[ast.stmt]:
    source = read(module)
    keep = kept_definitions(source, used, names.parts, names.factories)
    renames = {name: names((module, name)) for name in keep}
    clones = {key: names((module, CLONE + key)) for key in cloned_keys(used)}
    out = [own_copy(stmt, renames) for stmt in source.imports]
    for name, stmt in source.defs.items():
        if name in keep:
            out.append(own_copy(stmt, renames))
        if name == "defaultdict" and clones:
            out += default_dicts(stmt, clones, names.factories, renames)
    for stmt in out:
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


class Rewriter(FactoryRewriter):
    def __init__(self, imports: Imports, names: Names, tree: ast.Module, executable: bool) -> None:
        self.executable = executable
        self.imports = imports
        self.names = names
        self.functions = members(tree)
        self.problems: list[CompileError] = []
        self.used: dict[str, set[str]] = {}
        self.start_factories(tree)
        self.reads_toml = False
        self.parsers = self.parser_names(tree)

    def parser_names(self, tree: ast.Module) -> set[str]:
        found: set[str] = set()
        for node in walk(tree):
            call = assigned_call(node) if isinstance(node, ast.stmt) else None
            made = None if call is None else call.func
            name = assigned_name(node)
            if made is not None and name is not None and self.target(made) in PARSERS:
                found.add(name)
            if isinstance(node, ast.arg) and node.annotation is not None and self.target(node.annotation) in PARSERS:
                found.add(node.arg)
        return found

    def written_config(self, node: ast.Call, func: ast.Attribute) -> ast.expr | None:
        named = all(k.arg == "space_around_delimiters" for k in node.keywords)
        if not node.args or len(node.args) + len(node.keywords) > 2 or not named:
            return None
        sink, *rest = call_args(node)
        formatted = placed(ast.Attribute(func.value, "format_ini", ast.Load()), node)
        text = placed(ast.Call(formatted, rest, []), node)
        return self.visit(placed(ast.Call(placed(ast.Attribute(sink, "write", ast.Load()), node), [text], []), node))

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
        stmt.returns = stmt.returns or guessed_return(stmt)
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

    def expanding(self, kw: ast.keyword) -> ast.keyword:
        if kw.arg != "interpolation":
            return kw
        if not is_none(kw.value):
            self.problems.append(error_at(kw.value, Code.UNSUPPORTED_SYNTAX, INTERPOLATION, help_only(EXPANDS)))
        return placed(ast.keyword("expands", placed(ast.Constant(False), kw.value)), kw)

    def config_call(self, node: ast.Call, key: Key | None) -> ast.expr | None:
        func = node.func
        if key == TOML_LOADS:
            return self.toml(node)
        if key in PARSERS:
            node.keywords = [self.expanding(kw) for kw in node.keywords]
            return None
        if key == TOML_LOAD and len(node.args) == 1 and not isinstance(node.args[0], ast.Starred):
            read = called_method(node.args[0], "read", [], node)
            node.args = [called_method(read, "decode", [], node)]
            return self.toml(node)
        if isinstance(func, ast.Attribute) and func.attr == "write" and isinstance(func.value, ast.Name):
            return self.written_config(node, func) if func.value.id in self.parsers else None
        return None

    def visit_Call(self, node: ast.Call) -> ast.expr:
        key = self.target(node.func)
        lowered = self.config_call(node, key)
        if lowered is not None:
            return lowered
        made = None if key is None else self.formed(node, key)
        if made is not None:
            return made
        if key in OVERLOADS:
            return self.overloaded(node, key)
        self.generic_visit(node)
        return node

    def formed(self, node: ast.Call, key: Key) -> ast.expr | None:
        if key[0] == "operator" and key in FORMS:
            return self.getter(node, key[1])
        if key == PARTIAL:
            return self.partial(node)
        if key == DEFAULTDICT:
            return self.defaulted(node)
        if key in (CHAIN, PRODUCT):
            return self.expanded(node, key)
        problem = PREPARED[key](node) if key in PREPARED else None
        return None if problem is None else self.refused(node, problem)

    def expanded(self, node: ast.Call, key: Key) -> ast.expr | None:
        if key == CHAIN and len(node.args) > MOST_CHAINED:
            return self.refused(node, CHAINED)
        if key != PRODUCT or not has_keyword(node, "repeat"):
            return None
        variant = repeated_product(node)
        if variant is None:
            return self.refused(node, REPEATED_ONCE)
        node.keywords = []
        return self.calling(node, PRODUCT, variant)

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
        if (
            function is None
            or target is None
            or node.keywords
            or not fits
            or not all(is_literal(b) or isinstance(b, ast.Name) for b in bound)
        ):
            text = "`partial` takes a function of this module, and literals or variables for its first parameters"
            return self.refused(node, text)
        left = len(target.args.args) - len(bound)
        params = [self.names(("functools", f"partial{i}"), "partial") for i in range(left)]
        return partial_lambda(node, function, bound, params)

    def toml(self, node: ast.Call) -> ast.expr:
        visit_arguments(self, node)
        self.used.setdefault("tomllib", set()).add("loads")
        node.func = loaded(self.names(TOML_LOADS), node.func)
        self.reads_toml = True
        owner = placed(ast.Attribute(loaded("json", node), "loads", ast.Load()), node)
        return placed(ast.Call(owner, [node], []), node)

    def overloaded(self, node: ast.Call, key: Key) -> ast.expr:
        variant = next((name for name, wanted in OVERLOADS[key] if wanted(node)), key[1])
        return self.calling(node, key, variant)

    def calling(self, node: ast.Call, key: Key, variant: str) -> ast.expr:
        node.args = [a for a in map(self.visit, node.args) if isinstance(a, ast.expr)]
        node.keywords = [k for k in map(self.visit, node.keywords) if isinstance(k, ast.keyword)]
        node.func = self.replacement(node.func, (key[0], variant))
        return node


def include_library(tree: ast.Module, errors: Diagnostics, libraries: Libraries, executable: bool = True) -> None:
    problems: list[CompileError] = []
    imports = collect_imports(tree, problems)
    if not imports.statements:
        return
    problems += redefined(tree, imports)
    names = Names(tree, libraries.distinct_parts)
    rewriter = Rewriter(imports, names, tree, executable)
    rewriter.collect_factories(tree)
    body = rewriter.module(tree.body)
    problems += rewriter.problems
    if problems:
        raise CompileError(*(d for p in problems for d in p.diagnostics))
    tree.body = splice(body, imports, rewriter.used, names)
    if rewriter.reads_toml and not any(isinstance(s, ast.Import) and s.names[0].name == "json" for s in tree.body):
        tree.body.insert(0, placed(ast.Import([ast.alias("json")]), imports.first("tomllib")))
    errors.shown.update(names.shown())
    errors.homes.update({display(name): module for module, name in names.internal})
    errors.library_at = span_of(imports.statements[0][0])


def distinct_statements(statements: list[ast.stmt], seen: set[tuple[str | None, str]]) -> list[ast.stmt]:
    out: list[ast.stmt] = []
    for stmt in statements:
        if isinstance(stmt, ast.Import | ast.ImportFrom):
            module = stmt.module if isinstance(stmt, ast.ImportFrom) else None
            stmt.names = [a for a in stmt.names if (module, a.name) not in seen]
            seen |= {(module, a.name) for a in stmt.names}
            if not stmt.names:
                continue
        elif isinstance(stmt, ast.ClassDef):
            if (None, stmt.name) in seen:
                continue
            seen.add((None, stmt.name))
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
            out += distinct_statements(placed_at.get(id(stmt), []), seen)
    return out
