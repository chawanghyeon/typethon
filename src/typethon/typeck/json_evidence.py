import ast
from dataclasses import replace

from typethon.diagnostics.errors import Applicability, Fix, span_of, written_after
from typethon.middle.program import Func, Param
from typethon.middle.types import JSON_VALUE, JSONV, STR, DictT, Type, json_native, present
from typethon.syntax.astutil import source_text
from typethon.syntax.expressions import named as named_target
from typethon.syntax.expressions import string_literal
from typethon.syntax.rebinding import start, statement_at
from typethon.syntax.scopes import bound_names
from typethon.syntax.statements import assigned_target
from typethon.syntax.walk import walk
from typethon.typeck.lineage import PENDING
from typethon.typeck.param_evidence import Evidence, literal_type
from typethon.typeck.param_uses import callee_of, handed, paired
from typethon.typeck.state import FnCtxt

TABLE = DictT(STR, JSONV)
READ_BY_KEY = ("get", "pop", "setdefault")
TABLE_METHODS = {*READ_BY_KEY, "items", "keys", "values", "copy", "update"}


class JsonUses:
    def __init__(self, cx: FnCtxt, func: Func) -> None:
        self.cx, self.func = cx, func
        self.evidence = Evidence(cx, func)
        self.parents = self.evidence.parents
        self.local = bound_names(func.node)
        self.asked: set[str] = set()

    def of(self, p: Param) -> Type | None:
        uses = self.evidence.uses(p.name)
        if uses and self.table(uses):
            return TABLE
        return JSONV if any(map(self.written, uses)) and all(map(self.open, uses)) else None

    def table(self, uses: list[ast.Name]) -> bool:
        around = [self.parents.get(n) for n in uses]
        read = [p for p in around if isinstance(p, ast.Subscript | ast.Attribute)]
        fits = all(isinstance(p, ast.Subscript) or p.attr in TABLE_METHODS for p in read)
        return fits and any(map(self.keyed, read))

    def keyed(self, read: ast.Subscript | ast.Attribute) -> bool:
        if isinstance(read, ast.Subscript):
            return string_literal(read.slice) is not None
        call = self.parents.get(read)
        given = call.args if isinstance(call, ast.Call) and call.func is read else []
        return read.attr in READ_BY_KEY and bool(given) and string_literal(given[0]) is not None

    def open(self, e: ast.expr) -> bool:
        around = self.parents.get(e)
        if isinstance(around, ast.FormattedValue):
            return around.format_spec is None
        if isinstance(around, ast.Compare):
            return isinstance(around.ops[0], ast.Is | ast.IsNot) and len(around.ops) == 1
        tested = isinstance(around, ast.If | ast.IfExp | ast.While) and around.test is e
        return tested or self.written(e)

    def written(self, e: ast.expr) -> bool:
        around = self.parents.get(e)
        if isinstance(around, ast.Dict):
            return e in around.values and (self.mixed(around) or self.written(around))
        if isinstance(around, ast.List):
            return self.written(around)
        if isinstance(around, ast.keyword):
            around = self.parents.get(around)
        if isinstance(around, ast.Call):
            taken = [t for a, t in handed(self.cx, self.func, around, self.local) if a is e]
            return bool(taken) and all(present(t) in (JSONV, TABLE) and t != PENDING for t in taken)
        return self.kept(around, e) if isinstance(around, ast.Assign | ast.AnnAssign) else False

    def kept(self, s: ast.Assign | ast.AnnAssign, e: ast.expr) -> bool:
        target = assigned_target(s)
        if isinstance(target, ast.Subscript) and isinstance(target.value, ast.Name) and s.value is e:
            return self.held_table(target.value)
        if not isinstance(target, ast.Name) or s.value is not e or not isinstance(e, ast.Dict):
            return False
        name = self.cx.bindings.key(target)
        if name in self.asked:
            return False
        self.asked.add(name)
        found = any(self.written(n) for n in self.evidence.uses(name) if n is not target)
        self.asked.discard(name)
        return found

    def held_table(self, name: ast.Name) -> bool:
        key = self.cx.bindings.key(name)
        stored = [(s.targets[0], s.value) for s in self.evidence.assigns]
        given = [value for to, value in stored if isinstance(to, ast.Name) and self.cx.bindings.key(to) == key]
        return len(given) == 1 and isinstance(given[0], ast.Dict) and self.mixed(given[0])

    def mixed(self, e: ast.Dict) -> bool:
        kinds = {
            literal_type(self.cx, v) or type(v) for v in e.values if isinstance(v, ast.Constant | ast.Dict | ast.List)
        }
        return len(kinds) > 1


def literals_passed(cx: FnCtxt, func: Func, p: Param) -> set[Type | None]:
    found: set[Type | None] = set()
    for caller in list(cx.funcs.values()):
        local = bound_names(caller.node)
        for call in [n for n in walk(caller.node) if isinstance(n, ast.Call)]:
            if callee_of(cx, caller, call, local) is func:
                found |= {literal_type(cx, a) for a, to in paired(func, call, call.args) if to is p}
    return found


def type_from_json(cx: FnCtxt, func: Func, p: Param) -> Type | None:
    held = JsonUses(cx, func).of(p) if JSON_VALUE in cx.classes else None
    passed = literals_passed(cx, func, p) if held == JSONV else set()
    return next(iter(passed)) if len(passed) == 1 and None not in passed else held


def declared_any(cx: FnCtxt, target: ast.Name, *held: Type) -> Fix | None:
    if JSON_VALUE not in cx.classes or not all(map(json_native, held)):
        return None
    uses = JsonUses(cx, cx.current())
    named = uses.evidence.uses(cx.bindings.key(target))
    read = [n for n in named if isinstance(n.ctx, ast.Load)]
    source = cx.errors.text_at(target)
    first = min((n for n in named if n not in read), key=start, default=target)
    given = statement_at(source, start(first))
    if not read or not all(map(uses.written, read)) or not isinstance(given, ast.Assign) or len(given.targets) > 1:
        return None
    if not named_target(given.targets[0], (source_text(target),)):
        return None
    edit = written_after(given.targets[0], ": Any")
    place = replace(edit, span=replace(edit.span, file=span_of(target).file))
    message = f"annotate `{source_text(target)}: Any`, as its values are only written as JSON"
    return Fix(message, Applicability.UNSAFE, (place,), needs=(("typing", "Any"),))
