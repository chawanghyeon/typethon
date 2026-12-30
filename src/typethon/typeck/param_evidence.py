import ast
import re
from collections.abc import Callable, Iterator, Sequence
from contextlib import suppress
from typing import TypeGuard

from typethon.diagnostics.errors import CompileError
from typethon.lowering.builtin_lowering import KEYS
from typethon.middle.function_names import INIT
from typethon.middle.library import QUALIFIER, Picked
from typethon.middle.program import Func, FunctionValue, Param, ParamKind, Var
from typethon.middle.types import (
    BOOL,
    BYTES,
    EXCEPTION,
    FLOAT,
    INFERRED,
    INT,
    JSONV,
    NONE,
    PRIMS,
    STR,
    ClassT,
    CoroT,
    DictT,
    DynT,
    FnT,
    Kind,
    ListT,
    LitT,
    Mode,
    NewT,
    OpaqueT,
    SetT,
    TupleT,
    Type,
    UnionT,
    VarTupleT,
    combined_by,
    has_error,
    json_native,
    or_none,
    present,
    show,
)
from typethon.syntax.astutil import whole_function
from typethon.syntax.calls import STREAM_CALL, called_name, empty_display, empty_set, method_call, reads_bytes, starred
from typethon.syntax.expressions import dotted_name, int_literal, is_none, is_not, named, string_literal
from typethon.syntax.names import is_store, read_names
from typethon.syntax.rebinding import end, start
from typethon.syntax.scopes import bound_names, names_module
from typethon.syntax.statements import assigned_target, assigned_value, caught_classes
from typethon.syntax.walk import parents_in, walk
from typethon.typeck.annotations import new_type, resolve
from typethon.typeck.choices import Again
from typethon.typeck.lineage import PENDING, field_of_items, lineage, method_named, pending
from typethon.typeck.mixed_displays import record_type
from typethon.typeck.param_uses import (
    each_value,
    guessed,
    handed,
    handed_on,
    library_result,
    only_one,
    other_kinds,
    receiver_of,
    stored_field,
    usable,
)
from typethon.typeck.state import FnCtxt
from typethon.validate.function_rules import values_returned

TEXT_METHODS = set(dir(str)) - set(dir(bytes)) - set(dir(list))
SHARED_METHODS = set(dir(str)) - set(dir(list)) - set(dir(dict))
ONLY_OF_TEXTS = SHARED_METHODS - {"replace", "split", "join", "format", "encode"}
FILE_METHODS = {"read", "readline", "readlines", "write", "writelines", "flush", "seek", "tell", "close"}
LISTED = {"split", "rsplit", "splitlines"}
COUNTED = {"find", "rfind", "index", "rindex", "count"}
BYTES_WRITTEN = re.compile(
    r"\b[rR]?[bB][rR]?['\"]|\b(bytes|bytearray|BytesIO|BinaryIO|encode|decode)\b|['\"]\w*b\+?['\"]"
)
TAKES: dict[str, Type] = {"range": INT, "chr": INT, "hex": INT, "oct": INT, "bin": INT, "ord": STR}
TAKES |= {"int.from_bytes": BYTES}
LOOPS_OVER = ("all", "any", "enumerate", "iter", "len", "list", "reversed", "set", "sorted", "sum", "tuple", "zip")
ADDED_TO = {"append": ListT, "add": SetT}
BY_KEY = ("get", "pop", "setdefault")
COPIED = ("list", "dict", "set", "sorted", KEYS)
CHECKED = (ast.Call, ast.List, ast.Dict, ast.Set, ast.Tuple)
SCOPED = (ast.Lambda, ast.comprehension, ast.NamedExpr, ast.Await, ast.Yield, ast.YieldFrom)
COMPARED = (ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE)
ARITHMETIC = (ast.Add, ast.Sub, ast.Mult, ast.Div)
KEEPS_KIND = ("abs", "min", "max")
SIZED = (*KEEPS_KIND, "round")
SCALARS = (STR, INT, FLOAT, BYTES)
RESULTS: dict[str, Type] = {"len": INT, "ord": INT, "int": INT, "str": STR, "repr": STR, "chr": STR, "float": FLOAT}
RESULTS |= {"input": STR, "bool": BOOL, "isinstance": BOOL, "hex": STR, "oct": STR, "bin": STR, "bytes": BYTES}
TEXT_RESULTS = {"strftime", "isoformat", "hexdigest", "read_text", "as_posix"}
FILES: dict[Type, Type] = {ClassT("TextIO"): STR, ClassT("BinaryIO"): BYTES}
ITEMS: dict[Type, Type] = {STR: STR, BYTES: INT, JSONV: JSONV, **FILES}
TABLE = DictT(STR, JSONV)
FORMATS: dict[str, Type] = {**dict.fromkeys("bcdoxX", INT), "s": STR}
BUILTIN_NAMES = {name for kind in (str, bytes, list, dict, set, int) for name in dir(kind)} | FILE_METHODS
REPLACED_PARTS = 2
Source = tuple[ast.expr, bool, int | None]
UNREAD = ast.Constant(...)


def literal_type(cx: FnCtxt, value: ast.expr | None) -> Type | None:
    if isinstance(value, ast.Constant):
        return NONE if value.value is None else PRIMS.get(type(value.value).__name__)
    if isinstance(value, ast.JoinedStr):
        return STR
    if isinstance(value, ast.UnaryOp):
        return None if is_not(value) else literal_type(cx, value.operand)
    if isinstance(value, ast.Attribute) and named(value.value, cx.enums):
        return cx.enums[value.value.id].type()
    if not isinstance(value, ast.Tuple) or not value.elts:
        return None
    parts = [t for t in (literal_type(cx, part) for part in value.elts) if t is not None and t != NONE]
    return TupleT(tuple(parts)) if len(parts) == len(value.elts) else None


def is_text(e: ast.AST) -> bool:
    return isinstance(e, ast.Constant) and isinstance(e.value, str)


def plain(t: Type | None) -> Type | None:
    known = PRIMS[t.name] if isinstance(t, LitT) else t
    return None if known is None or known in (PENDING, INFERRED, NONE) or has_error(known) else known


def one_of(found: list[Type | None]) -> Type | None:
    known = {show(t): t for t in found if t is not None}
    typed = [t for t in known.values() if t != JSONV] or [*known.values()]
    return typed[0] if len(typed) == 1 else None


def one_number(found: list[Type]) -> Type | None:
    return FLOAT if set(found) == {INT, FLOAT} else one_of([*found])


def of_text(call: ast.Call, method: str) -> bool:
    return method != "replace" or len(call.args) >= REPLACED_PARTS


def started_empty(value: ast.expr) -> bool:
    return empty_display(value) or empty_set(value, ("list", "dict", "set"))


def only(found: list[Type | None]) -> Type | None:
    if any(t is None for t in found):
        return None
    known = [t for t in found if t is not None]
    if JSONV in known:
        return JSONV if all(map(json_native, known)) else None
    return one_of([*known])


def table_type(key: Type | None, value: Type | None) -> Type | None:
    return None if key is None or value is None else DictT(STR if key == JSONV else key, value)


def is_loop(s: ast.AST | None) -> TypeGuard[ast.For | ast.AsyncFor]:
    return isinstance(s, ast.For | ast.AsyncFor)


def gives_again(s: ast.stmt, uses: list[ast.Name]) -> TypeGuard[ast.Assign]:
    return isinstance(s, ast.Assign) and any(target in uses for target in s.targets)


class Evidence:
    def __init__(self, cx: FnCtxt, func: Func, shared: dict[str, "Evidence"] | None = None) -> None:
        self.cx = cx
        self.func = func
        self.shared = {} if shared is None else shared
        self.shared[func.name] = self
        self.body = whole_function(func.node)
        self.parents = parents_in(self.body)
        self.params = {p.name: p for p in func.params}
        inside = list(walk(self.body))
        self.nodes = [n for n in inside if isinstance(n, ast.Name)]
        self.calls = [n for n in inside if isinstance(n, ast.Call)]
        self.assigns = [n for n in inside if isinstance(n, ast.Assign)]
        self.methods = {f.node.name for f in cx.funcs.values() if f.owner is not None and f.node.lineno > 0}
        self.declared: dict[str, ast.expr] = {}
        self.sources: dict[str, list[Source]] = {}
        self.caught: dict[str, ast.ExceptHandler] = {}
        for n in inside:
            self.keep_source(n)
        self.known: dict[str, Type | None] = {}
        self.local = bound_names(self.body)
        self.texts_only = BYTES_WRITTEN.search(cx.errors.text_at(func.node)) is None

    def other(self, func: Func) -> "Evidence":
        return self.shared.get(func.name) or Evidence(self.cx, func, self.shared)

    def start(self) -> None:
        for evidence in self.shared.values():
            evidence.known.clear()

    def keep_source(self, n: ast.AST) -> None:
        if isinstance(n, ast.Assign):
            for target in n.targets:
                self.bind(target, n.value, False)
        elif isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name):
            self.declared[self.cx.bindings.key(n.target)] = n.annotation
        elif isinstance(n, ast.NamedExpr):
            self.bind(n.target, n.value, False)
        elif isinstance(n, ast.For | ast.comprehension):
            self.bind(n.target, n.iter, True)
        elif isinstance(n, ast.withitem) and n.optional_vars is not None:
            self.bind(n.optional_vars, n.context_expr, False)
        elif isinstance(n, ast.ExceptHandler) and n.name is not None:
            self.caught[self.cx.bindings.handlers.get(n, n.name)] = n

    def bind(self, target: ast.expr, value: ast.expr, looped: bool) -> None:
        parts = [*enumerate(target.elts)] if isinstance(target, ast.Tuple | ast.List) else [(None, target)]
        for at, part in parts:
            if isinstance(part, ast.Name):
                self.sources.setdefault(self.cx.bindings.key(part), []).append((value, looped, at))
            elif isinstance(part, ast.Tuple | ast.List):
                self.bind(part, UNREAD, looped)

    def once(self, key: str, find: Callable[[], Type | None]) -> Type | None:
        if key not in self.known:
            self.known[key] = None
            self.known[key] = find()
        return self.known[key]

    def uses(self, name: str) -> list[ast.Name]:
        found = [n for n in self.nodes if self.cx.bindings.key(n) == name]
        looped = next((s.body for n in found if is_loop(s := self.parents.get(n)) and s.target is n), [])
        block = self.body.body if name in self.params else looped
        given = next((s for s in block if gives_again(s, found)), None)
        return found if given is None else [n for n in found if start(n) < end(given) and n not in given.targets]

    def of(self, name: str) -> Type | None:
        return self.once(f"of {name}", lambda: self.read_as(self.uses(name)))

    def read_as(self, uses: list[ast.Name]) -> Type | None:
        kind = self.distinct_with(uses)
        if kind is not None:
            return kind
        shown = [t for use in uses for t in self.shown_by(use) if t is not None]
        typed = [t for t in shown if t != JSONV]
        whole = {*typed} == {FLOAT} and any(map(self.stored_whole, uses))
        found = INT if whole else (one_number(typed) if typed else self.taken(uses)) or self.class_with(uses)
        return found or (JSONV if shown and not typed else None)

    def stored_whole(self, use: ast.expr) -> bool:
        around = self.parents.get(use)
        while isinstance(around, ast.Call) and named(around.func, KEEPS_KIND) and use in around.args:
            use, around = around, self.parents.get(around)
        return isinstance(around, ast.Assign) and self.target_type(around, use) == INT

    def captured(self) -> Iterator[tuple[ast.expr, Type]]:
        for made in [n for n in walk(self.body) if isinstance(n, FunctionValue)]:
            inner = self.cx.loose.get(made.func)
            for a, p in zip(made.captures, [] if inner is None else inner.params, strict=False):
                t = None if inner is None else guessed(self.cx, inner, p)
                if t is not None:
                    yield a, t

    def taken(self, uses: Sequence[ast.expr]) -> Type | None:
        given = [pair for call in self.calls for pair in handed(self.cx, self.func, call, self.local, guess=True)]
        given += self.captured()
        found = [present(t) for a, t in given if any(a is use for use in uses)]
        exact = [t for t in found if t is not None and t != JSONV and not isinstance(t, UnionT)]
        return one_of([t for t in exact if usable(t) or isinstance(t, NewT)])

    def handed_on(self, call: ast.Call, name: str) -> list[Type]:
        return handed_on(self.cx, self.func, call, self.local, name)

    def shown_by(self, use: ast.expr) -> Iterator[Type | None]:
        parent = self.parents.get(use)
        if parent is not None:
            yield getattr(self, f"in_{type(parent).__name__}", self.nowhere)(parent, use)

    def around_number(self, use: ast.expr) -> list[ast.expr] | None:
        whole, beside = use, list[ast.expr]()
        while (parent := self.parents.get(whole)) is not None:
            if isinstance(parent, ast.BinOp) and isinstance(parent.op, ARITHMETIC):
                beside.append(parent.right if parent.left is whole else parent.left)
            elif isinstance(parent, ast.Compare) and all(isinstance(op, COMPARED) for op in parent.ops):
                return [*beside, *(e for e in (parent.left, *parent.comparators) if e is not whole)]
            elif not isinstance(parent, ast.UnaryOp) and called_name(parent) not in SIZED:
                break
            whole = parent
        return beside if whole is not use else None

    def number(self, name: str) -> Type | None:
        around = [(use, self.around_number(use)) for use in self.uses(name)]
        if not around or any(others is None and any(self.shown_by(use)) for use, others in around):
            return None
        beside = [self.scalar(e) for _, others in around for e in others or ()]
        return FLOAT if FLOAT in beside else INT

    def nowhere(self, parent: ast.AST, use: ast.expr) -> Type | None:
        return None

    def in_BinOp(self, e: ast.BinOp, use: ast.expr) -> Type | None:
        other = self.scalar(e.right if e.left is use else e.left)
        if isinstance(e.op, ast.Mult) and other in (STR, BYTES):
            return INT
        if isinstance(e.op, ast.Mod | ast.Div) and other in (STR, BYTES):
            return None
        return None if isinstance(e.op, ast.Mult) and other == INT and self.looped(e) else other

    def looped(self, e: ast.expr) -> bool:
        around = self.parents.get(e)
        if isinstance(around, ast.Call):
            return named(around.func, LOOPS_OVER) and e in around.args
        return isinstance(around, ast.For | ast.comprehension) and around.iter is e

    def in_Compare(self, e: ast.Compare, use: ast.expr) -> Type | None:
        if len(e.ops) != 1:
            return self.scalar(e.left) if isinstance(e.ops[0], COMPARED) else None
        other = e.comparators[0] if e.left is use else e.left
        if isinstance(e.ops[0], COMPARED):
            return self.scalar(other)
        if e.left is not use or not isinstance(e.ops[0], ast.In | ast.NotIn):
            return None
        return self.member_of(other)

    def member_of(self, held: ast.expr) -> Type | None:
        if is_text(held):
            return STR
        if isinstance(held, ast.Tuple | ast.List | ast.Set):
            return self.one_type(held.elts)
        t = self.type_of(held)
        return t.key if isinstance(t, DictT) else t.elem if isinstance(t, ListT | SetT) else None

    def in_BoolOp(self, e: ast.BoolOp, use: ast.expr) -> Type | None:
        return self.type_of(e.values[-1]) if isinstance(e.op, ast.Or) and e.values[-1] is not use else None

    def in_IfExp(self, e: ast.IfExp, use: ast.expr) -> Type | None:
        if e.test is use:
            return self.type_of(e.orelse) if isinstance(use, ast.Name) and named(e.body, (use.id,)) else None
        return self.type_of(e.orelse if e.body is use else e.body)

    def in_Assign(self, s: ast.Assign, use: ast.expr) -> Type | None:
        if use not in s.targets:
            return self.target_type(s, use)
        turned = isinstance(s.value, ast.Call) and isinstance(use, ast.Name) and use.id in read_names(s.value)
        return None if turned else self.type_of(s.value)

    def target_type(self, s: ast.Assign, use: ast.expr) -> Type | None:
        target = assigned_target(s)
        return present(None if target is None or assigned_value(s) is not use else self.type_of(target))

    def in_AugAssign(self, s: ast.AugAssign, use: ast.expr) -> Type | None:
        return self.scalar(s.value if s.target is use else s.target)

    def in_Return(self, s: ast.Return, use: ast.expr) -> Type | None:
        return present(plain(self.func.returned))

    def in_Slice(self, e: ast.Slice, use: ast.expr) -> Type | None:
        return INT

    def in_FormattedValue(self, e: ast.FormattedValue, use: ast.expr) -> Type | None:
        parts = e.format_spec.values if isinstance(e.format_spec, ast.JoinedStr) else []
        spec = string_literal(parts[0]) if len(parts) == 1 and e not in self.cx.truncated else None
        if spec is None or "%" in spec or e.conversion != -1:
            return None
        return FORMATS.get(spec[-1:])

    def in_List(self, e: ast.List, use: ast.expr) -> Type | None:
        others = [self.type_of(part) for part in e.elts if part is not use]
        known = [t for t in others if t is not None]
        return one_of([*known]) if len(known) > 1 and isinstance(e.ctx, ast.Load) else None

    def in_Starred(self, e: ast.Starred, use: ast.expr) -> Type | None:
        around = self.parents.get(e)
        item = self.in_List(around, e) if isinstance(around, ast.List) else None
        return None if item is None else ListT(item)

    def in_Subscript(self, e: ast.Subscript, use: ast.expr) -> Type | None:
        if e.slice is not use:
            return self.stored_table(e)
        t = self.type_of(e.value)
        return t.key if isinstance(t, DictT) else INT if isinstance(t, ListT) or t in (STR, BYTES) else None

    def stored_table(self, e: ast.Subscript) -> Type | None:
        around = self.parents.get(e)
        stored = isinstance(around, ast.AugAssign) or (isinstance(around, ast.Assign) and e in around.targets)
        table = self.table_of([e.slice], [around.value]) if stored else None
        return table if isinstance(table, DictT) and table.key != INT else None

    def in_Call(self, e: ast.Call, use: ast.expr) -> Type | None:
        if e.func is use:
            return self.called_as(e)
        if use not in e.args:
            return None
        taken = TAKES.get(dotted_name(e.func) or "")
        if taken is not None:
            return taken
        if named(e.func, COPIED):
            return one_of(list(self.shown_by(e)))
        if isinstance(e.func, ast.Attribute):
            return self.given_to_method(e.func)
        return None

    def called_as(self, e: ast.Call) -> Type | None:
        given = [t for t in map(self.type_of, e.args) if t is not None]
        gives = self.result_wanted(e)
        whole = len(given) == len(e.args) and not e.keywords
        return FnT(tuple(given), gives) if whole and gives is not None else None

    def result_wanted(self, e: ast.Call) -> Type | None:
        around = self.parents.get(e)
        if isinstance(around, ast.Expr):
            return NONE
        if getattr(around, "test", None) is e or (isinstance(around, ast.expr) and is_not(around)):
            return BOOL
        if isinstance(around, ast.comprehension) and e in around.ifs:
            return BOOL
        if isinstance(around, ast.Return):
            return self.in_Return(around, e)
        return self.target_type(around, e) if isinstance(around, ast.Assign) else self.taken([e])

    def given_to_method(self, f: ast.Attribute) -> Type | None:
        if f.attr in self.methods or (isinstance(f.value, ast.Name) and names_module(f.value)):
            return None
        held = self.type_of(f.value)
        if f.attr == "join" and (is_text(f.value) or held == STR):
            return ListT(STR)
        if f.attr == "write":
            return STR if held is None and self.texts_only else None if held is None else FILES.get(held)
        if f.attr in BY_KEY and isinstance(held, DictT):
            return held.key
        if f.attr in ("append", "remove") and isinstance(held, ListT):
            return held.elem
        return held.elem if f.attr == "add" and isinstance(held, SetT) else None

    def in_Attribute(self, e: ast.Attribute, use: ast.expr) -> Type | None:
        call = self.parents.get(e)
        if not isinstance(call, ast.Call) or call.func is not e or e.attr in self.methods:
            return None
        if e.attr in SHARED_METHODS:
            return self.text_type(e.attr, call) if of_text(call, e.attr) else None
        if e.attr == "decode":
            return BYTES if all(map(is_text, call.args)) else None
        if e.attr in ADDED_TO and len(call.args) == 1:
            item = self.type_of(call.args[0])
            return None if item is None else ADDED_TO[e.attr](item)
        around = self.parents.get(call)
        if e.attr == "items" and isinstance(around, ast.For | ast.comprehension) and around.iter is call:
            entry = self.bound_type(around.target)
            return DictT(*entry.elems) if isinstance(entry, TupleT) and len(entry.elems) == 2 else None
        return self.file_type(e, use)

    def text_type(self, method: str, call: ast.Call) -> Type | None:
        if method in TEXT_METHODS:
            return STR
        given = self.scalar(call.args[0]) if call.args else None
        if given in (STR, BYTES):
            return given
        return STR if self.texts_only else self.passed_along(method, call)

    def passed_along(self, method: str, call: ast.Call) -> Type | None:
        if self.text_result(STR, method) != STR:
            return None
        around = self.parents.get(call)
        target = assigned_target(around) if isinstance(around, ast.Assign) else None
        kept = self.of(self.cx.bindings.key(target)) if isinstance(target, ast.Name) else None
        asked = one_of([*self.shown_by(call), kept]) or self.taken([call])
        return next((t for t in (STR, BYTES) if t == asked), None)

    def file_type(self, e: ast.Attribute, use: ast.expr) -> Type | None:
        methods = self.file_methods(self.cx.bindings.key(use)) if isinstance(use, ast.Name) else []
        crossing = one_of([*map(self.crossing, methods)])
        return next((file for file, held in FILES.items() if held == crossing), None)

    def file_methods(self, name: str) -> list[ast.Attribute]:
        read = [p for n in self.uses(name) if isinstance(p := self.parents.get(n), ast.Attribute)]
        called = {p.attr for p in read}
        return read if called <= FILE_METHODS and called - {"close"} else []

    def crossing(self, method: ast.Attribute) -> Type | None:
        call = self.parents.get(method)
        if not isinstance(call, ast.Call) or call.func is not method:
            return None
        if method.attr == "write":
            return self.scalar(call.args[0]) if call.args else None
        if method.attr not in ("read", "readline"):
            return None
        return self.taken([call]) or one_of([t for t in self.shown_by(call) if t in (STR, BYTES)])

    def unread_file(self, name: str) -> Type | None:
        return ClassT("TextIO") if self.file_methods(name) else None

    def in_For(self, s: ast.For | ast.comprehension, use: ast.expr) -> Type | None:
        item = self.bound_type(s.target) if s.iter is use else None
        return None if item is None else ListT(item)

    in_comprehension = in_For

    def bound_type(self, target: ast.expr) -> Type | None:
        if isinstance(target, ast.Name):
            return self.of(self.cx.bindings.key(target)) if is_store(target) else None
        if not isinstance(target, ast.Tuple):
            return None
        parts = [t for t in map(self.bound_type, target.elts) if t is not None]
        return TupleT(tuple(parts)) if len(parts) == len(target.elts) else None

    def read_of(self, uses: Sequence[ast.expr]) -> set[str]:
        return {p.attr for n in uses if isinstance(p := self.parents.get(n), ast.Attribute)}

    def distinct_with(self, uses: Sequence[ast.expr]) -> Type | None:
        cx, read = self.cx, self.read_of(uses)
        joined = any(map(self.joined, uses))
        if read <= BUILTIN_NAMES and not joined:
            return None
        kinds = [(name, cx.libraries.distinct_named(name)) for name in cx.new_types]
        kinds = [(name, kind) for name, kind in kinds if not joined or (kind is not None and ast.Div in kind.operators)]
        fits = [name for name, kind in kinds if kind is not None and self.has_all(name, read)]
        return new_type(cx, fits[0]) if len(fits) == 1 else None

    def joined(self, use: ast.expr) -> bool:
        e = self.parents.get(use)
        divided = isinstance(e, ast.BinOp) and isinstance(e.op, ast.Div) and e.left is use
        return divided and isinstance(e, ast.BinOp) and self.type_of(e.right) == STR

    def has_all(self, label: str, read: set[str]) -> bool:
        return all(f"{label}{QUALIFIER}{attribute}" in self.cx.funcs for attribute in read)

    def class_with(self, uses: Sequence[ast.expr]) -> Type | None:
        cx, read = self.cx, self.read_of(uses)
        if not read:
            return None
        known = [name for name in cx.classes if name not in cx.generic_classes]
        written = [name for name in known if cx.classes[name].node.lineno > 0]
        if len(read) > 1 or read & self.methods - BUILTIN_NAMES:
            found = self.widest([n for n in written if read <= self.members(n) and self.takes_calls(n, uses)])
            if found is not None:
                return found
        if len(read) < 2 or read <= BUILTIN_NAMES:
            return self.own_class(read)
        public = [name for name in known if name not in written and name in cx.errors.shown]
        return self.widest([name for name in public if read <= self.members(name)])

    def own_class(self, read: set[str]) -> Type | None:
        own = self.func.owner
        written = [name for name in self.cx.classes if self.cx.classes[name].node.lineno > 0]
        alone = own in written and [name for name in written if read <= self.members(name)] == [own]
        return ClassT(own) if own is not None and alone and own not in self.cx.generic_classes else None

    def takes_calls(self, name: str, uses: Sequence[ast.expr]) -> bool:
        read = [p for n in uses if isinstance(p := self.parents.get(n), ast.Attribute)]
        calls = [(p.attr, c) for p in read if isinstance(c := self.parents.get(p), ast.Call) and c.func is p]
        return all(self.takes(method_named(self.cx, ClassT(name), attr), call) for attr, call in calls)

    def takes(self, method: Func | None, call: ast.Call) -> bool:
        if method is None or method.node.args.vararg is not None or starred(call.args):
            return True
        a = method.node.args
        return len(call.args) + bool(method.receiver) <= len(a.posonlyargs) + len(a.args)

    def widest(self, holding: list[str]) -> Type | None:
        tops = [name for name in holding if not set(lineage(self.cx, name)[1:]) & set(holding)]
        return ClassT(tops[0]) if len(tops) == 1 else None

    def members(self, name: str) -> set[str]:
        own = {f.node.name for f in self.cx.funcs.values() if f.owner in lineage(self.cx, name)}
        return own | set(self.cx.classes[name].fields)

    def scalar(self, e: ast.expr) -> Type | None:
        t = self.type_of(e)
        return t if t in SCALARS else None

    def type_of(self, e: ast.expr) -> Type | None:
        if isinstance(e, ast.JoinedStr):
            return STR
        checked = plain(self.cx.types.get(e))
        if checked is not None:
            return checked
        found = literal_type(self.cx, e) or getattr(self, f"type_{type(e).__name__}", self.unknown)(e)
        return plain(found or (self.checked(e) if isinstance(e, CHECKED) and not empty_display(e) else None))

    def unknown(self, e: ast.expr) -> Type | None:
        return None

    def item_of(self, e: ast.expr) -> Type | None:
        items = self.items_called(e) if isinstance(e, ast.Call) else None
        if items is not None:
            return items
        held = self.type_of(e)
        inner = field_of_items(self.cx, held)
        if isinstance(held, ClassT) and inner is not None:
            held = self.cx.classes[held.name].fields[inner]
        if isinstance(held, ListT | SetT):
            return held.elem
        if isinstance(held, DictT):
            return held.key
        if isinstance(held, TupleT):
            return only([*held.elems])
        return None if held is None else ITEMS.get(held)

    def items_called(self, e: ast.Call) -> Type | None:
        name, method = called_name(e), method_call(e)
        if name == "range":
            return INT
        if name in ("enumerate", "zip"):
            parts = [t for t in map(self.item_of, e.args[: 1 if name == "enumerate" else None]) if t is not None]
            elems = (*((INT,) if name == "enumerate" else ()), *parts)
            return TupleT(elems) if parts and len(parts) == (1 if name == "enumerate" else len(e.args)) else None
        held = None if method is None or e.args else self.type_of(method[1].value)
        held = TABLE if held == JSONV else held
        if method is None or not isinstance(held, DictT):
            return None
        return {"items": TupleT((held.key, held.value)), "values": held.value}.get(method[1].attr)

    def source_type(self, source: Source) -> Type | None:
        value, looped, at = source
        if looped and at is not None and isinstance(value, ast.Call):
            if at == 0 and called_name(value) == "enumerate":
                return INT
            if called_name(value) == "zip" and at < len(value.args) and not starred(value.args):
                return self.item_of(value.args[at])
        whole = self.type_of(value) if looped and at is not None else None
        if isinstance(whole, DictT) and at in (0, 1) and not isinstance(whole.key, TupleT):
            return whole.value if at else whole.key
        held = self.item_of(value) if looped else self.type_of(value)
        if at is None or held == JSONV:
            return held
        held = present(held)
        if isinstance(held, ListT) and not looped:
            return held.elem
        return held.elems[at] if isinstance(held, TupleT) and at < len(held.elems) else None

    def type_Name(self, e: ast.Name) -> Type | None:
        key = self.cx.bindings.key(e)
        param = self.params.get(e.id)
        if param is not None and key == e.id:
            return self.param_type(param)
        if e.id == "self" and self.func.name.endswith(".__init__") and self.func.owner is not None:
            return ClassT(self.func.owner)
        constant = self.cx.module.constants.get(e.id)
        if constant is not None and key not in self.sources:
            return literal_type(self.cx, constant.value)
        var = self.func.vars.get(key)
        held = None if var is None or (self.func.name, key) in self.cx.retyped else plain(var.type)
        if held is not None or key in self.sources or key in self.declared:
            return held or self.once(f"name {key}", lambda: self.local_type(key))
        if key in self.caught:
            return self.exception_type(self.caught[key])
        init = self.cx.funcs.get(INIT)
        return init.vars[e.id].type if init is not None and e.id in init.vars else None

    def exception_type(self, handler: ast.ExceptHandler) -> Type:
        names = [kind.id for kind in caught_classes(handler) if named(kind, self.cx.module.thrown.bases)]
        whole = len(names) == len(caught_classes(handler)) == 1
        return self.cx.libraries.object_type(names[0]) if whole else EXCEPTION

    def local_type(self, key: str) -> Type | None:
        if key in self.declared:
            with suppress(CompileError):
                return resolve(self.cx, self.declared[key])
        sources = self.sources.get(key, [])
        given = [self.source_type(source) for source in sources]
        unknown = [value for (value, _, _), t in zip(sources, given, strict=True) if t is None]
        lost = (self.func.name, key) in self.cx.retyped and not all(map(self.reads_pending, unknown))
        found = None if lost else one_of(given)
        if found in (None, JSONV) and any(looped for _, looped, _ in sources):
            return self.of(key) or found
        return found or (self.filled(key) if all(started_empty(value) for value, _, _ in sources) else None)

    def reads_pending(self, value: ast.expr) -> bool:
        fields = [n for n in walk(value) if isinstance(n, ast.Attribute)]
        return any(self.cx.classes[t.name].fields.get(n.attr) == PENDING for n in fields for t in self.holders(n))

    def holders(self, e: ast.Attribute) -> list[ClassT]:
        t = present(self.type_of(e.value))
        return [t] if isinstance(t, ClassT) and t.name in self.cx.classes else []

    def filled(self, key: str) -> Type | None:
        around = [(n, self.parents.get(n)) for n in self.uses(key)]
        read = [p for n, p in around if isinstance(p, ast.Attribute) and p.attr in ADDED_TO]
        added = [call.args[0] for p in read if isinstance(call := self.parents.get(p), ast.Call) and call.args]
        if added:
            item = one_of([self.type_kept(value) for value in added])
            return None if item is None else ADDED_TO[read[0].attr](item)
        stores = [(p, self.parents.get(p)) for n, p in around if isinstance(p, ast.Subscript) and p.value is n]
        kept = [(p.slice, s.value) for p, s in stores if isinstance(s, ast.Assign) and p in s.targets]
        return self.table_of([k for k, _ in kept], [value for _, value in kept])

    def type_kept(self, value: ast.expr) -> Type | None:
        t = self.type_of(value)
        return present(t) if isinstance(value, ast.Name) and self.asked_none(value.id) else t

    def asked_none(self, name: str) -> bool:
        asked = [n for n in walk(self.body) if isinstance(n, ast.Compare) and named(n.left, (name,))]
        return any(is_none(n.comparators[0]) for n in asked)

    def table_of(self, keys: Sequence[ast.expr], values: Sequence[ast.expr]) -> Type | None:
        return table_type(self.together(keys), self.together(values))

    def may_be_none(self, e: ast.expr) -> bool:
        if is_none(e):
            return True
        param = self.params.get(e.id) if isinstance(e, ast.Name) and e.id not in self.sources else None
        if param is None or not pending(param) or param.default is None or not is_none(param.default):
            return False
        around = self.parents.get(e)
        while around is not None and not isinstance(around, ast.If | ast.IfExp | ast.BoolOp):
            around = self.parents.get(around)
        return around is None

    def together(self, parts: Sequence[ast.expr]) -> Type | None:
        t = only([self.type_of(part) for part in parts])
        return or_none(t) if t is not None and any(map(self.may_be_none, parts)) else t

    def param_type(self, param: Param) -> Type | None:
        if not pending(param):
            return param.type
        t = plain(guessed(self.cx, self.func, param))
        if param.kind in (ParamKind.POSITIONAL, ParamKind.KEYWORD):
            read = t or self.of(param.name)
            return None if t is None and present(read) == FLOAT else read
        return None if t is None else ListT(t) if param.kind is ParamKind.PACKED else DictT(STR, t)

    def distinct_result(self, held: NewT, name: str) -> Type | None:
        func = self.cx.funcs.get(f"{held.label}{QUALIFIER}{name}")
        return None if func is None else func.returned

    def type_Attribute(self, e: ast.Attribute) -> Type | None:
        held = present(self.type_of(e.value))
        if isinstance(held, NewT):
            return self.distinct_result(held, e.attr)
        owner = self.cx.classes.get(held.name) if isinstance(held, ClassT | DynT) else None
        if held is None or owner is None:
            return None
        if e.attr in owner.fields:
            return plain(owner.fields[e.attr]) or self.field_type(owner.name, e.attr)
        method = method_named(self.cx, held, e.attr)
        return self.result_of(method) if method is not None and method.decorator == "property" else None

    def field_type(self, owner: str, name: str) -> Type | None:
        init = self.cx.funcs.get(f"{owner}.__init__")
        evidence = None if init is None else self.other(init)
        return None if evidence is None else evidence.once(f"field {name}", lambda: evidence.stored_in(name))

    def stored_in(self, name: str) -> Type | None:
        stores = [n for n in walk(self.body) if isinstance(n, ast.Assign | ast.AnnAssign)]
        kept = [s for s in stores if stored_field(assigned_target(s), receiver_of(self.func)) == name]
        values = [value for value in map(assigned_value, kept) if value is not None]
        return self.one_type(values)

    def result_of(self, func: Func) -> Type | None:
        if func.generator or func.name in self.cx.libraries.unplaced:
            return self.cx.libraries.unplaced.get(func.name)
        return plain(func.returned) or self.other(func).once("return", self.other(func).returned_type)

    def returned_type(self) -> Type | None:
        return self.either([*values_returned(self.body)])

    def either(self, values: Sequence[ast.expr]) -> Type | None:
        given = [value for value in values if not is_none(value)]
        found = only([self.type_of(value) for value in given]) or self.by_parts(given)
        return or_none(found) if found is not None and len(given) < len(values) else found

    def by_parts(self, values: Sequence[ast.expr]) -> Type | None:
        rows = [value.elts for value in values if isinstance(value, ast.Tuple)]
        if len(rows) < len(values) or len({len(row) for row in rows}) != 1:
            return None
        parts = [self.either(column) for column in zip(*rows, strict=True)]
        known = [t for t in parts if t is not None]
        return TupleT(tuple(known)) if known and len(known) == len(parts) else None

    def one_type(self, parts: Sequence[ast.expr]) -> Type | None:
        return one_of([self.type_of(part) for part in parts])

    def type_List(self, e: ast.List) -> Type | None:
        item = self.one_type(e.elts)
        lacking = item is not None and any(map(self.may_be_none, e.elts))
        return None if item is None else ListT(or_none(item) if lacking else item)

    def type_Dict(self, e: ast.Dict) -> Type | None:
        keys = [key for key in e.keys if key is not None]
        table = self.table_of(keys, e.values) if len(keys) == len(e.values) else None
        kinds = {show(t): t for t in map(self.type_of, e.values) if t is not None}
        mixed = len(kinds) > 1 and all(json_native(t) and not isinstance(t, NewT) for t in kinds.values())
        return table or (record_type(self.cx, e) if mixed else None)

    def type_Set(self, e: ast.Set) -> Type | None:
        item = self.one_type(e.elts)
        return None if item is None else SetT(item)

    def type_ListComp(self, e: ast.ListComp) -> Type | None:
        item = self.type_of(e.elt)
        return None if item is None else ListT(item)

    def type_SetComp(self, e: ast.SetComp) -> Type | None:
        item = self.type_of(e.elt)
        return None if item is None else SetT(item)

    def type_DictComp(self, e: ast.DictComp) -> Type | None:
        return self.table_of([e.key], [e.value])

    def type_Await(self, e: ast.Await) -> Type | None:
        held = self.type_of(e.value)
        return held.result if isinstance(held, CoroT) else held

    def type_NamedExpr(self, e: ast.NamedExpr) -> Type | None:
        return self.type_of(e.value)

    def type_UnaryOp(self, e: ast.UnaryOp) -> Type | None:
        return BOOL if is_not(e) else self.type_of(e.operand)

    def type_BinOp(self, e: ast.BinOp) -> Type | None:
        left, right = self.type_of(e.left), self.type_of(e.right)
        if left == STR and isinstance(e.op, ast.Mod):
            return STR
        ruled = next((t for t in (left, right) if isinstance(t, OpaqueT)), None)
        if isinstance(e.op, ast.Div) and ruled is None:
            return FLOAT if {left, right} & {INT, FLOAT} else left
        moved = isinstance(e.op, ast.Add | ast.Sub) and None in (left, right)
        if ruled is not None and moved and not ruled.rules.number:
            return None
        if ruled is not None:
            step = combined_by(ruled.rules, e.op, left or ruled, right or ruled)
            return ruled if step is None else step[0] if None not in (left, right) or step[0] == ruled else None
        texts = [t for t in (left, right) if t in (STR, BYTES)]
        if isinstance(e.op, ast.Mult) and texts:
            return texts[0]
        return FLOAT if {left, right} == {INT, FLOAT} else one_of([left, right])

    def type_IfExp(self, e: ast.IfExp) -> Type | None:
        parts = [e.body, e.orelse]
        t = only([held for held in map(self.type_of, parts) if held is not None])
        return or_none(t) if t is not None and any(map(is_none, parts)) else t

    def type_BoolOp(self, e: ast.BoolOp) -> Type | None:
        return self.one_type(e.values)

    def type_Compare(self, e: ast.Compare) -> Type | None:
        return BOOL

    def method_result(self, e: ast.Call, f: ast.Attribute) -> Type | None:
        held = present(self.type_of(f.value))
        method = None if held is None else method_named(self.cx, held, f.attr)
        if isinstance(held, NewT):
            return self.distinct_result(held, f.attr)
        if method is not None:
            return self.result_of(form_of(self.cx, method, e.args))
        if f.attr in TEXT_RESULTS and f.attr not in self.methods:
            return STR
        if held is not None and held in FILES:
            line = FILES[held]
            return line if f.attr in ("read", "readline") else ListT(line) if f.attr == "readlines" else None
        table = TABLE if held == JSONV and f.attr in BY_KEY else held
        if isinstance(table, DictT):
            return (
                self.found_by_key(table, e, f) if f.attr in BY_KEY and e.args else table if f.attr == "copy" else None
            )
        told = f.attr in ONLY_OF_TEXTS and f.attr not in self.methods and of_text(e, f.attr)
        unknown = held is None and self.texts_only and told
        text = STR if unknown else held
        return self.text_result(text, f.attr) if text is not None and text in (STR, BYTES) else None

    def found_by_key(self, table: DictT, e: ast.Call, f: ast.Attribute) -> Type:
        absent = f.attr == "get" and len(e.args) == 1 and table is not TABLE
        return or_none(table.value) if absent else table.value

    def text_result(self, held: Type, name: str) -> Type | None:
        if name in ("encode", "decode", "hex"):
            return BYTES if name == "encode" else STR
        if name not in SHARED_METHODS:
            return None
        if name in LISTED or name in COUNTED:
            return ListT(held) if name in LISTED else INT
        if name in ("partition", "rpartition"):
            return TupleT((held, held, held))
        return BOOL if name.startswith("is") or name.endswith("with") else held

    def type_Tuple(self, e: ast.Tuple) -> Type | None:
        parts = [t for t in map(self.type_of, e.elts) if t is not None]
        return TupleT(tuple(parts)) if parts and len(parts) == len(e.elts) else None

    def type_Call(self, e: ast.Call) -> Type | None:
        if isinstance(e.func, ast.Attribute):
            return self.method_result(e, e.func) or self.made_by(e.func) or library_result(self.cx, e, self.local)
        if not isinstance(e.func, ast.Name) or e.func.id in self.local:
            value = self.type_of(e.func)
            return plain(value.ret) if isinstance(value, FnT) else None
        name = e.func.id
        if name in self.cx.classes and name not in self.cx.generic_classes:
            return ClassT(name)
        if name in self.cx.new_types:
            return new_type(self.cx, name)
        known = self.cx.funcs.get(name)
        if known is not None:
            return self.checked(e) if known.patterns and known.node.lineno < 1 else self.result_of(known)
        return RESULTS.get(name) or self.builtin_result(name, e) or self.opaque(e.func)

    def opaque(self, e: ast.expr) -> Type | None:
        name = e.id if isinstance(e, ast.Name) and e.id not in self.local else ""
        return self.cx.libraries.scoped_type(name, self.cx.module.brought) or self.cx.libraries.types.get(name)

    def made_by(self, f: ast.Attribute) -> Type | None:
        t = self.opaque(f.value)
        return t if isinstance(t, OpaqueT) and f.attr in self.cx.libraries.classes.get(t.name, ()) else None

    def builtin_result(self, name: str, e: ast.Call) -> Type | None:
        if name == STREAM_CALL:
            return ClassT("BinaryIO" if reads_bytes(e) else "TextIO")
        if name == "open":
            given = [*e.args[1:2], *(kw.value for kw in e.keywords if kw.arg == "mode")]
            mode = string_literal(given[0]) if given else "r"
            return None if mode is None else ClassT("BinaryIO" if "b" in mode else "TextIO")
        if name in ("list", "sorted", "set", KEYS) and e.args:
            item = self.item_of(e.args[0])
            return None if item is None else SetT(item) if name in ("set", KEYS) else ListT(item)
        if name == "tuple" and e.args:
            item = self.item_of(e.args[0])
            return None if item is None else VarTupleT(item)
        return self.picked(name, e) if name in ("min", "max", "sum") else None

    def picked(self, name: str, e: ast.Call) -> Type | None:
        if name != "sum" and len(e.args) > 1:
            return one_of([self.type_of(a) for a in e.args])
        other = [self.type_of(kw.value) for kw in e.keywords if kw.arg == "default"]
        t = only_one([*map(self.item_of, e.args), *other])
        return t if name != "sum" or t in (INT, FLOAT) else None

    def checked(self, e: ast.expr) -> Type | None:
        inside = [*walk(e)]
        if self.cx.probing or self.body is not self.func.node or any(isinstance(n, SCOPED) for n in inside):
            return None
        read = [n for n in inside if isinstance(n, ast.Name) and n.id in self.local]
        held = {self.cx.bindings.key(n): self.type_of(n) for n in read}
        if None in held.values():
            return None
        outer, self.cx.probing = self.cx.func, True
        self.cx.func = outer or self.func
        whole = self.cx.func.vars
        self.cx.func.vars = {**whole, **{name: Var(Kind.READ, t, name) for name, t in held.items() if t is not None}}
        try:
            return self.cx.enter.expr(self.cx, self.cx.bindings.copied(e), None, Mode.READ)
        except (CompileError, Again):
            return None
        finally:
            self.cx.func.vars = whole
            self.cx.func, self.cx.probing = outer, False

    def type_Subscript(self, e: ast.Subscript) -> Type | None:
        held = self.type_of(e.value)
        if held in (STR, JSONV) or isinstance(e.slice, ast.Slice):
            return held
        if isinstance(held, TupleT):
            at = e.slice.value if isinstance(e.slice, ast.Constant) else None
            return held.elems[at] if isinstance(at, int) and at < len(held.elems) else None
        method = method_named(self.cx, held, "__getitem__") if isinstance(held, ClassT) else None
        if method is not None:
            return self.result_of(form_of(self.cx, method, [e.slice]))
        return held.elem if isinstance(held, ListT) else held.value if isinstance(held, DictT) else None


def form_of(cx: FnCtxt, method: Func, args: list[ast.expr]) -> Func:
    first = not args or (len(args) == 1 and int_literal(args[0]) == 0)
    others = [name for name, other in cx.libraries.variants_of(method.name) if other.picked is Picked.NOTHING]
    return next((cx.funcs[name] for name in others if first and name in cx.funcs), method)


def type_from_operations(evidence: Evidence, param: Param) -> Type | None:
    evidence.start()
    t = evidence.of(param.name)
    if param.kind in (ParamKind.POSITIONAL, ParamKind.KEYWORD):
        return None if t is None or other_kinds(evidence.body, param.name, t) else t
    given = [pair for call in evidence.calls for pair in evidence.handed_on(call, param.name)]
    return (None if t is None else each_value(param.kind, t)) or one_of([*given])
