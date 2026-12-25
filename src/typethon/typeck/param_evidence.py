import ast
import re
from collections.abc import Iterator
from contextlib import suppress

from typethon.diagnostics.errors import CompileError
from typethon.middle.program import INIT, Func, Param, ParamKind
from typethon.middle.types import (
    BOOL,
    BYTES,
    FLOAT,
    INFERRED,
    INT,
    NONE,
    PRIMS,
    STR,
    ClassT,
    DictT,
    EnumT,
    FnT,
    ListT,
    LitT,
    Mode,
    OptT,
    SetT,
    TupleT,
    Type,
)
from typethon.syntax.expressions import is_not, named
from typethon.syntax.names import is_store
from typethon.syntax.scopes import bound_names, names_module
from typethon.syntax.statements import assigned_target, assigned_value
from typethon.syntax.walk import parents_in, walk
from typethon.typeck.lineage import PENDING, lineage
from typethon.typeck.state import FnCtxt

TEXT_METHODS = set(dir(str)) - set(dir(bytes)) - set(dir(list))
SHARED_METHODS = set(dir(str)) - set(dir(list)) - set(dir(dict))
FILE_METHODS = {"read", "readline", "readlines", "write", "writelines", "flush", "seek", "tell", "close"}
LISTED = {"split", "rsplit", "splitlines"}
COUNTED = {"find", "rfind", "index", "rindex", "count"}
BYTES_WRITTEN = re.compile(
    r"\b[rR]?[bB][rR]?['\"]|\b(bytes|bytearray|BytesIO|BinaryIO|encode|decode)\b|['\"]\w*b\+?['\"]"
)
TAKES: dict[str, Type] = {"range": INT, "chr": INT, "hex": INT, "oct": INT, "bin": INT, "ord": STR}
BY_KEY = ("get", "pop", "setdefault")
COPIED = ("list", "dict", "set", "sorted")
COMPARED = (ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE)
SCALARS = (STR, INT, FLOAT, BYTES)
RESULTS: dict[str, Type] = {"len": INT, "ord": INT, "int": INT, "str": STR, "repr": STR, "chr": STR, "float": FLOAT}


def literal_type(cx: FnCtxt, value: ast.expr | None) -> Type | None:
    if isinstance(value, ast.Constant):
        return NONE if value.value is None else PRIMS.get(type(value.value).__name__)
    if isinstance(value, ast.UnaryOp):
        return None if is_not(value) else literal_type(cx, value.operand)
    if isinstance(value, ast.Attribute) and named(value.value, cx.enums):
        return EnumT(value.value.id)
    if not isinstance(value, ast.Tuple) or not value.elts:
        return None
    parts = [t for t in (literal_type(cx, part) for part in value.elts) if t is not None and t != NONE]
    return TupleT(tuple(parts)) if len(parts) == len(value.elts) else None


def is_text(e: ast.AST) -> bool:
    return isinstance(e, ast.Constant) and isinstance(e.value, str)


def plain(t: Type | None) -> Type | None:
    known = PRIMS[t.name] if isinstance(t, LitT) else t
    return None if known in (PENDING, INFERRED, NONE) else known


def one_of(found: list[Type | None]) -> Type | None:
    known = {t for t in found if t is not None}
    return known.pop() if len(known) == 1 else None


class Evidence:
    def __init__(self, cx: FnCtxt, func: Func) -> None:
        self.cx = cx
        self.func = func
        self.parents = parents_in(func.node)
        self.params = {p.name: p for p in func.params}
        self.nodes = [n for n in walk(func.node) if isinstance(n, ast.Name)]
        self.methods = {f.node.name for f in cx.funcs.values() if f.owner is not None}
        loops = [n for n in walk(func.node) if isinstance(n, ast.For | ast.comprehension)]
        self.loops = {cx.bindings.key(n.target): n.iter for n in loops if isinstance(n.target, ast.Name)}
        self.assigns = [n for n in walk(func.node) if isinstance(n, ast.Assign)]
        self.asked: set[str] = set()
        self.local = bound_names(func.node)
        self.texts_only = BYTES_WRITTEN.search(cx.errors.text_at(func.node)) is None

    def uses(self, name: str) -> list[ast.Name]:
        return [n for n in self.nodes if self.cx.bindings.key(n) == name]

    def of(self, name: str) -> Type | None:
        if name in self.asked:
            return None
        self.asked.add(name)
        try:
            uses = self.uses(name)
            return one_of([t for use in uses for t in self.shown_by(use)]) or self.class_with(uses)
        finally:
            self.asked.discard(name)

    def shown_by(self, use: ast.expr) -> Iterator[Type | None]:
        parent = self.parents.get(use)
        if parent is not None:
            yield getattr(self, f"in_{type(parent).__name__}", self.nowhere)(parent, use)

    def nowhere(self, parent: ast.AST, use: ast.expr) -> Type | None:
        return None

    def in_BinOp(self, e: ast.BinOp, use: ast.expr) -> Type | None:
        other = self.scalar(e.right if e.left is use else e.left)
        if isinstance(e.op, ast.Mult) and other in (STR, BYTES):
            return INT
        if isinstance(e.op, ast.Mod) and other in (STR, BYTES):
            return None
        return other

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
            return one_of([self.type_of(part) for part in held.elts])
        t = self.type_of(held)
        return t.key if isinstance(t, DictT) else t.elem if isinstance(t, ListT | SetT) else None

    def in_BoolOp(self, e: ast.BoolOp, use: ast.expr) -> Type | None:
        return self.type_of(e.values[-1]) if isinstance(e.op, ast.Or) and e.values[-1] is not use else None

    def in_IfExp(self, e: ast.IfExp, use: ast.expr) -> Type | None:
        if e.test is use:
            return self.type_of(e.orelse) if isinstance(use, ast.Name) and named(e.body, (use.id,)) else None
        return self.type_of(e.orelse if e.body is use else e.body)

    def in_Assign(self, s: ast.Assign, use: ast.expr) -> Type | None:
        return self.type_of(s.value) if use in s.targets else self.target_type(s, use)

    def target_type(self, s: ast.Assign, use: ast.expr) -> Type | None:
        target = assigned_target(s)
        held = None if target is None or assigned_value(s) is not use else self.type_of(target)
        return held.inner if isinstance(held, OptT) else held

    def in_AugAssign(self, s: ast.AugAssign, use: ast.expr) -> Type | None:
        return self.scalar(s.value if s.target is use else s.target)

    def in_Return(self, s: ast.Return, use: ast.expr) -> Type | None:
        held = plain(self.func.returned)
        return held.inner if isinstance(held, OptT) else held

    def in_Slice(self, e: ast.Slice, use: ast.expr) -> Type | None:
        return INT

    def in_Subscript(self, e: ast.Subscript, use: ast.expr) -> Type | None:
        if e.slice is not use:
            return None
        t = self.type_of(e.value)
        return t.key if isinstance(t, DictT) else INT if isinstance(t, ListT) or t in (STR, BYTES) else None

    def in_Call(self, e: ast.Call, use: ast.expr) -> Type | None:
        if e.func is use:
            return self.called_as(e)
        if use not in e.args:
            return None
        if isinstance(e.func, ast.Name) and e.func.id in TAKES:
            return TAKES[e.func.id]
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
        return self.in_Return(around, e) if isinstance(around, ast.Return) else None

    def given_to_method(self, f: ast.Attribute) -> Type | None:
        if f.attr in self.methods or (isinstance(f.value, ast.Name) and names_module(f.value)):
            return None
        held = self.type_of(f.value)
        if f.attr == "join" and (is_text(f.value) or held == STR):
            return ListT(STR)
        if f.attr == "write":
            return None if held == ClassT("BinaryIO") else STR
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
            return self.text_type(e.attr, call)
        if e.attr == "append" and len(call.args) == 1:
            item = self.type_of(call.args[0])
            return None if item is None else ListT(item)
        around = self.parents.get(call)
        if e.attr == "items" and isinstance(around, ast.For | ast.comprehension) and around.iter is call:
            entry = self.bound_type(around.target)
            return DictT(*entry.elems) if isinstance(entry, TupleT) and len(entry.elems) == 2 else None
        return self.file_type(e, use)

    def text_type(self, method: str, call: ast.Call) -> Type | None:
        if method in TEXT_METHODS:
            return STR
        given = self.scalar(call.args[0]) if call.args else None
        return given if given in (STR, BYTES) else STR if self.texts_only else None

    def file_type(self, e: ast.Attribute, use: ast.expr) -> Type | None:
        if not isinstance(use, ast.Name):
            return None
        called = {
            p.attr for n in self.uses(self.cx.bindings.key(use)) if isinstance(p := self.parents.get(n), ast.Attribute)
        }
        return ClassT("TextIO") if called <= FILE_METHODS and called - {"close"} else None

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

    def class_with(self, uses: list[ast.Name]) -> Type | None:
        cx = self.cx
        read = {p.attr for n in uses if isinstance(p := self.parents.get(n), ast.Attribute)}
        if not read:
            return None
        written = [name for name, c in cx.classes.items() if c.node.lineno > 0 and name not in cx.generic_classes]
        holding = [name for name in written if read <= self.members(name)]
        tops = [name for name in holding if not set(lineage(cx, name)[1:]) & set(holding)]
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
        found = literal_type(self.cx, e) or getattr(self, f"type_{type(e).__name__}", self.unknown)(e)
        return plain(found)

    def unknown(self, e: ast.expr) -> Type | None:
        return None

    def looped_type(self, key: str) -> Type | None:
        iterated = self.loops.pop(key)
        try:
            held = self.type_of(iterated)
        finally:
            self.loops[key] = iterated
        if isinstance(iterated, ast.Call) and named(iterated.func, ("range",)):
            return INT
        if isinstance(held, ListT | SetT):
            return held.elem
        return held.key if isinstance(held, DictT) else held or self.of(key)

    def type_Name(self, e: ast.Name) -> Type | None:
        key = self.cx.bindings.key(e)
        if key in self.loops:
            return self.looped_type(key)
        param = self.params.get(e.id)
        if param is not None:
            return self.param_type(param)
        constant = self.cx.module.constants.get(e.id)
        if constant is not None:
            return literal_type(self.cx, constant.value)
        given = [s.value for s in self.assigns if named(s.targets[0], (e.id,))]
        if given and e.id not in self.asked:
            self.asked.add(e.id)
            found = one_of([self.type_of(value) for value in given])
            self.asked.discard(e.id)
            return found
        init = self.cx.funcs.get(INIT)
        return init.vars[e.id].type if init is not None and e.id in init.vars else None

    def param_type(self, param: Param) -> Type | None:
        if param.type != PENDING:
            return param.type
        return self.of(param.name) if param.kind in (ParamKind.POSITIONAL, ParamKind.KEYWORD) else None

    def type_Attribute(self, e: ast.Attribute) -> Type | None:
        held = self.type_of(e.value)
        owner = self.cx.classes.get(held.name) if isinstance(held, ClassT) else None
        return None if owner is None else owner.fields.get(e.attr)

    def type_List(self, e: ast.List) -> Type | None:
        item = one_of([self.type_of(part) for part in e.elts])
        return None if item is None else ListT(item)

    def type_BinOp(self, e: ast.BinOp) -> Type | None:
        return one_of([self.type_of(e.left), self.type_of(e.right)])

    def type_IfExp(self, e: ast.IfExp) -> Type | None:
        return one_of([self.type_of(e.body), self.type_of(e.orelse)])

    def type_BoolOp(self, e: ast.BoolOp) -> Type | None:
        return one_of([self.type_of(value) for value in e.values])

    def type_Compare(self, e: ast.Compare) -> Type | None:
        return BOOL

    def method_result(self, f: ast.Attribute) -> Type | None:
        held = self.type_of(f.value)
        if isinstance(held, ClassT):
            method = self.cx.funcs.get(f"{held.name}.{f.attr}")
            return None if method is None else NONE if method.generator else method.returned
        if held not in (STR, BYTES) or f.attr not in SHARED_METHODS:
            return None
        if f.attr in LISTED or f.attr in COUNTED:
            return ListT(held) if f.attr in LISTED else INT
        return BOOL if f.attr.startswith("is") or f.attr.endswith("with") else held

    def type_Tuple(self, e: ast.Tuple) -> Type | None:
        parts = [t for t in map(self.type_of, e.elts) if t is not None]
        return TupleT(tuple(parts)) if parts and len(parts) == len(e.elts) else None

    def type_Call(self, e: ast.Call) -> Type | None:
        if isinstance(e.func, ast.Attribute):
            return self.method_result(e.func) or self.checked(e)
        if not isinstance(e.func, ast.Name):
            return None
        if e.func.id in self.cx.classes and e.func.id not in self.cx.generic_classes:
            return ClassT(e.func.id)
        known = self.cx.funcs.get(e.func.id)
        if known is None:
            return RESULTS.get(e.func.id) or self.checked(e)
        return NONE if known.generator else known.returned

    def checked(self, e: ast.Call) -> Type | None:
        if self.local & {n.id for n in walk(e) if isinstance(n, ast.Name)}:
            return None
        with suppress(CompileError):
            return self.cx.enter.expr(self.cx, self.cx.bindings.copied(e), None, Mode.READ)
        return None

    def type_Subscript(self, e: ast.Subscript) -> Type | None:
        held = self.type_of(e.value)
        if held == STR or isinstance(e.slice, ast.Slice):
            return held
        return held.elem if isinstance(held, ListT) else held.value if isinstance(held, DictT) else None


def type_from_operations(cx: FnCtxt, func: Func, param: Param) -> Type | None:
    t = Evidence(cx, func).of(param.name)
    if param.kind is ParamKind.PACKED:
        return t.elem if isinstance(t, ListT) else None
    if param.kind is ParamKind.KWARGS:
        return t.value if isinstance(t, DictT) else None
    return t
