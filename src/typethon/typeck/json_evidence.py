import ast
from collections.abc import Sequence
from dataclasses import replace

from typethon.diagnostics.errors import Applicability, Fix, span_of, written_after
from typethon.middle.program import Param, ParamKind
from typethon.middle.types import JSON_VALUE, JSONV, STR, ListT, Type, json_native, present
from typethon.syntax.astutil import source_text
from typethon.syntax.calls import calls_builtin
from typethon.syntax.expressions import named as named_target
from typethon.syntax.expressions import string_literal
from typethon.syntax.rebinding import start, statement_at
from typethon.syntax.statements import assigned_target
from typethon.syntax.walk import walk
from typethon.typeck.lineage import PENDING
from typethon.typeck.param_evidence import TABLE, Evidence, literal_type
from typethon.typeck.param_uses import handed, receiver_of, stored_field
from typethon.typeck.state import FnCtxt

KINDS = ("dict", "list", "str")
READ_BY_KEY = ("get", "pop", "setdefault")
TABLE_METHODS = {*READ_BY_KEY, "items", "keys", "values", "copy", "update"}


def tests_kind(call: ast.Call) -> bool:
    return calls_builtin(call, "isinstance") and any(named_target(part, KINDS) for part in walk(call.args[1]))


class JsonUses:
    def __init__(self, evidence: Evidence) -> None:
        self.cx, self.func = evidence.cx, evidence.func
        self.evidence = evidence
        self.parents, self.local = evidence.parents, evidence.local
        self.asked: set[str] = set()

    def of(self, p: Param) -> Type | None:
        uses = self.evidence.uses(p.name)
        if uses and self.table(uses):
            return TABLE
        if any(map(self.tables, uses)):
            return ListT(TABLE)
        if any(map(self.tested, uses)):
            return JSONV
        if any(map(self.key, uses)):
            return STR
        return JSONV if any(map(self.written, uses)) and all(map(self.open, uses)) else None

    def key(self, use: ast.Name) -> bool:
        table = self.parents.get(use)
        if not isinstance(table, ast.Dict) or use in table.values:
            return False
        others = [k for k in table.keys if k is not use]
        return self.written(table) or any(isinstance(k, ast.Constant) and isinstance(k.value, str) for k in others)

    def tables(self, use: ast.Name) -> bool:
        loop = self.parents.get(use)
        target = loop.target if isinstance(loop, ast.For | ast.comprehension) and loop.iter is use else None
        held = self.evidence.uses(self.cx.bindings.key(target)) if isinstance(target, ast.Name) else []
        return bool(held) and self.table(held)

    def tested(self, use: ast.Name) -> bool:
        call = self.parents.get(use)
        return isinstance(call, ast.Call) and call.args[:1] == [use] and tests_kind(call)

    def kept_in(self, use: ast.Name) -> str | None:
        s = self.parents.get(use)
        kept = isinstance(s, ast.Assign | ast.AnnAssign) and s.value is use
        return stored_field(assigned_target(s), receiver_of(self.func)) if kept else None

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
            taken = [t for a, t in handed(self.cx, self.func, around, self.local, guess=True) if a is e]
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


def tested_any(evidence: Evidence, p: Param, tests: Sequence[ast.Call]) -> Type | None:
    if JSON_VALUE not in evidence.cx.classes:
        return None
    found, uses = JsonUses(evidence), evidence.uses(p.name)
    fields = {call.args[0].attr for call in tests if isinstance(call.args[0], ast.Attribute) and tests_kind(call)}
    return JSONV if any(found.tested(use) or found.kept_in(use) in fields for use in uses) else None


def type_from_json(evidence: Evidence, p: Param) -> Type | None:
    if JSON_VALUE not in evidence.cx.classes:
        return None
    evidence.start()
    held = JsonUses(evidence).of(p)
    return JSONV if p.kind is ParamKind.KWARGS and held == TABLE else held


def declared_any(cx: FnCtxt, target: ast.Name, *held: Type) -> Fix | None:
    if JSON_VALUE not in cx.classes or not all(map(json_native, held)):
        return None
    uses = JsonUses(Evidence(cx, cx.current()))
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
