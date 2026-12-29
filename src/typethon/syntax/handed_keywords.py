import ast
import re
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass

from typethon.diagnostics.errors import Edit, Span, source_lines
from typethon.diagnostics.private_names import PRIVATE, written_tree
from typethon.syntax.annotation_parts import last_name, name_of, present_members, unquoted
from typethon.syntax.calls import called_name, calls_within
from typethon.syntax.declarations import classes_by_name, decorated_by
from typethon.syntax.expressions import dotted_name, is_none, leaves, named
from typethon.syntax.imports import imports_in
from typethon.syntax.keyword_reads import (
    KeyRead,
    Method,
    Passed,
    Written,
    between,
    handed_names,
    key_reads,
    names_apart,
    written_reads,
)
from typethon.syntax.names import is_dunder, read_names, stores_among
from typethon.syntax.rebinding import Position, end, mentions, outside_texts, start
from typethon.syntax.scope_renames import called_as, handed_over
from typethon.syntax.scopes import bound_names, own_parameters
from typethon.syntax.statements import assigned_name, assigned_targets, assigned_value
from typethon.syntax.walk import walk

COMMA = re.compile(rb"\s*,\s*")
SHARES_CLASS = {"staticmethod", "classmethod"}
PLAIN_BASES = {"object", "ABC", "Protocol", "Generic"}
RECEIVERS = ("self", "cls")


@dataclass(frozen=True)
class Spread:
    call: ast.Call
    first: Position
    value: ast.expr


@dataclass(frozen=True)
class Packed:
    function: Method
    arg: ast.arg
    spread: Spread | None
    names: Passed
    written: Written


def spreads(call: ast.Call) -> list[Spread]:
    keys = [Spread(call, (k.lineno, k.col_offset), k.value) for k in call.keywords if k.arg is None]
    return [*keys, *(Spread(call, start(a), a.value) for a in call.args if isinstance(a, ast.Starred))]


def every_function(trees: list[ast.Module]) -> list[Method]:
    return [n for tree in trees for n in walk(tree) if isinstance(n, Method)]


def packed_uses(function: Method, arg: ast.arg) -> tuple[bool, Spread | None, list[KeyRead]]:
    uses = [n for s in function.body for n in mentions(s, arg.arg)]
    outside = {n for s in function.body for n in outside_texts(s)}
    held = [s for call in calls_within(function) if call in outside for s in spreads(call) if s.value in uses]
    reads = key_reads(function, arg.arg)
    seen = len(uses) == len(held) + len(reads) and len(held) < 2 and all(read.node in outside for read in reads)
    ahead = not held or all(end(read.held) <= held[0].first for read in reads)
    return seen and ahead, held[0] if held else None, reads


def noted(nodes: list[ast.AST]) -> set[ast.AST]:
    held = [getattr(n, part, None) for n in nodes for part in ("annotation", "returns")]
    return {n for note in held if isinstance(note, ast.expr) for n in walk(note)}


def remade(cls: ast.ClassDef) -> bool:
    calls = calls_within(cls)
    return any(called_name(c) == "cls" or called_name(c.func) == "type" for c in calls)


def class_like(name: str) -> bool:
    return name.lstrip("_")[:1].isupper()


class Callers:
    def __init__(self, trees: list[ast.Module]) -> None:
        self.trees = trees
        self.functions = every_function(trees)
        self.classes = {name: cls for tree in trees for name, cls in classes_by_name(walk(tree)).items()}
        self.seen: set[str] = set()
        nodes = [n for tree in trees for n in walk(tree)]
        self.assigned = [n for n in nodes if isinstance(n, ast.Assign | ast.AnnAssign)]
        self.arguments = [n for n in nodes if isinstance(n, ast.arg)]
        self.stored = Counter(map(dotted_name, stores_among(nodes)))
        renamed = {i.local for tree in trees for i in imports_in(tree) if i.local != i.name}
        assigned = {name for n in self.assigned if (name := assigned_name(n))}
        self.own = {*self.classes, *renamed, *assigned, *(f.name for f in self.functions)}

    def home(self, function: Method) -> ast.Module:
        return next(tree for tree in self.trees if any(n is function for n in walk(tree)))

    def owner(self, function: Method) -> str:
        return next((name for name, cls in self.classes.items() if function in cls.body), "")

    def alone(self, function: Method, called: str) -> bool:
        marks, owner = {last_name(d) for d in function.decorator_list}, self.owner(function)
        if function.name == "__init__":
            made_by_name = owner in self.classes and not remade(self.classes[owner])
            return not marks and made_by_name and not self.kept(called, True)
        others = [self.owner(f) for f in self.functions if f.name == function.name and f is not function]
        apart = not others or (bool(owner) and all(o and not self.related(o, owner) for o in others))
        plain = marks <= SHARES_CLASS and not is_dunder(function.name)
        return apart and plain and self.in_program(owner) and not self.kept(called, False)

    def lineage(self, name: str) -> set[str]:
        found, work = set[str](), [name]
        while work:
            held = work.pop()
            if held not in found:
                found.add(held)
                bases = self.classes[held].bases if held in self.classes else []
                work += [name_of(b.value if isinstance(b, ast.Subscript) else b) for b in bases]
        return found

    def related(self, a: str, b: str) -> bool:
        return any({a, b} <= self.lineage(name) for name in self.classes)

    def in_program(self, name: str) -> bool:
        seen, work = set[str](), [name] if name else []
        while work:
            held = work.pop()
            if held in PLAIN_BASES or held in seen:
                continue
            if held not in self.classes:
                return False
            seen.add(held)
            bases = [b.value if isinstance(b, ast.Subscript) else b for b in self.classes[held].bases]
            work += [name_of(b) if isinstance(b, ast.Name) or name_of(b) in PLAIN_BASES else "" for b in bases]
        return True

    def kept(self, called: str, of_class: bool) -> bool:
        for nodes in [list(walk(tree)) for tree in self.trees]:
            beside = noted(nodes) if of_class else set[ast.AST]()
            beside |= {n.func for n in nodes if isinstance(n, ast.Call)}
            if of_class:
                beside |= {n.value for n in nodes if isinstance(n, ast.Attribute)}
            read = [n for n in nodes if isinstance(n, ast.Name | ast.Attribute) and last_name(n) == called]
            if any(n not in beside for n in read):
                return True
        return False

    def holds(self, tree: ast.Module, owner: str) -> set[str]:
        made = {assigned_name(n) or "" for n in walk(tree) if called_name(assigned_value(n) or n) == owner}
        entered = [i.optional_vars for n in walk(tree) if isinstance(n, ast.With | ast.AsyncWith) for i in n.items]
        return {"self", "cls", owner, *made, *(n.id for n in entered if isinstance(n, ast.Name))}

    def outside_type(self, annotation: ast.expr | None) -> bool:
        names = [name_of(member) for member in present_members(annotation)]
        return bool(names) and all(class_like(n) and n not in self.own and n not in ("Any", "Self") for n in names)

    def outside_value(self, value: ast.expr) -> bool:
        if isinstance(value, ast.BoolOp | ast.IfExp):
            return all(map(self.outside_value, value.values if isinstance(value, ast.BoolOp) else leaves(value)))
        if isinstance(value, ast.Name):
            given = [a.annotation for a in self.arguments if a.arg == value.id]
            return bool(given) and value.id not in self.own and all(map(self.outside_type, given))
        made = name_of(value.func) if isinstance(value, ast.Call) else ""
        return is_none(value) or (class_like(made) and made not in self.own)

    def outside_object(self, base: ast.expr) -> bool:
        path = dotted_name(base)
        if path is None:
            return False
        held = [n for n in self.assigned if path in map(dotted_name, assigned_targets(n))]
        given = [a.annotation for a in self.arguments if a.arg == path]
        typed = [*given, *(n.annotation for n in held if isinstance(n, ast.AnnAssign))]
        made = [n.value for n in held if n.value is not None and not is_none(n.value)]
        known = all(map(self.outside_type, typed)) and all(map(self.outside_value, made))
        return bool(typed or made) and known and self.stored[path] == len(held)

    def elsewhere(self, tree: ast.Module, call: ast.Call, owner: str) -> bool:
        base = call.func.value if owner and isinstance(call.func, ast.Attribute) else None
        if base is None:
            return False
        if named(base, RECEIVERS):
            around = [c.name for c in walk(tree) if isinstance(c, ast.ClassDef) and call in set(walk(c))]
            return bool(around) and not self.related(around[-1], owner)
        return self.outside_object(base)

    def certain(self, tree: ast.Module, call: ast.Call, owner: str) -> bool:
        if isinstance(call.func, ast.Name):
            return True
        base = call.func.value if isinstance(call.func, ast.Attribute) else None
        known = called_name(base or call) == owner or named(base, self.holds(tree, owner))
        return known or (base is not None and self.typed_as(tree, call, base, owner))

    def typed_as(self, tree: ast.Module, call: ast.Call, base: ast.expr, owner: str) -> bool:
        path = dotted_name(base)
        kind = ast.ClassDef if isinstance(base, ast.Attribute) else Method
        around = [n for n in walk(tree) if isinstance(n, kind) and call in set(walk(n))]
        nodes = list(walk(around[-1])) if around and path else []
        noted = [n.annotation for n in nodes if isinstance(n, ast.arg) and n.arg == path]
        noted += [n.annotation for n in nodes if isinstance(n, ast.AnnAssign) and dotted_name(n.target) == path]
        members = [present_members(unquoted(note)) if note is not None else [] for note in noted]
        return bool(members) and all(held and all(name_of(m) == owner for m in held) for held in members)

    def calls(self, function: Method, called: str) -> Iterator[tuple[ast.Module, ast.Call]]:
        for tree in self.trees:
            for call in calls_within(tree):
                if last_name(call.func) == called:
                    yield tree, call

    def handed_on(self, call: ast.Call) -> Passed | None:
        names: Passed = {}
        for value in [k.value for k in call.keywords if k.arg is None]:
            around = [f for f in self.functions if call in set(walk(f)) and f.args.kwarg is not None]
            outer = next((f for f in around if named(value, (getattr(f.args.kwarg, "arg", ""),))), None)
            arg = None if outer is None else outer.args.kwarg
            if outer is None or arg is None:
                return None
            alone, _, reads = packed_uses(outer, arg)
            found = self.passed(outer, arg) if alone else None
            if found is None:
                return None
            names |= dict.fromkeys(handed_names(found, reads), False)
        return names

    def passed(self, function: Method, arg: ast.arg) -> Passed | None:
        called = called_as(self.home(function), function)
        lent = any(handed_over(tree, called) for tree in self.trees)
        if called in self.seen or lent or not self.alone(function, called):
            return None
        self.seen.add(called)
        taken = {a.arg for a in own_parameters(function.args)} - {arg.arg}
        found: list[Passed] = []
        for tree, call in self.calls(function, called):
            if self.elsewhere(tree, call, self.owner(function)):
                continue
            own = {k.arg: True for k in call.keywords if k.arg is not None and k.arg not in taken}
            above = self.handed_on(call)
            further = None if above is None else {name: False for name in above if name not in taken}
            sure = self.certain(tree, call, self.owner(function))
            if further is None or (not sure and (own or further or spreads(call))):
                return None
            found.append(further | own)
        self.seen.discard(called)
        names = dict.fromkeys(name for each in found for name in each)
        return {name: all(each.get(name, False) for each in found) for name in names}


def fills_places(function: Method, calls: list[ast.Call], method: bool) -> bool:
    receiver = method and not decorated_by(function, "staticmethod")
    places = len(function.args.posonlyargs) + len(function.args.args) - receiver
    return any(len(c.args) > places or any(isinstance(a, ast.Starred) for a in c.args) for c in calls)


def packed_at(texts: list[str], source: str, place: Position) -> Packed | None:
    trees = [written_tree(text) for text in texts]
    callers = Callers(trees)
    home = trees[texts.index(source)]
    for function in every_function([home]):
        for arg in (function.args.vararg, function.args.kwarg):
            if arg is not None and start(arg) == place:
                return packed_of(callers, source, home, function, arg)
    return None


def free_to_name(function: Method, spread: Spread | None, names: Passed, reads: list[KeyRead]) -> bool:
    given = set() if spread is None else {k.arg for k in spread.call.keywords}
    read = {r.key: r for r in reads}
    free = names.keys() - read.keys()
    renamed = any(PRIVATE.fullmatch(name) for name in (*names, *read))
    apart = all(names_apart(function, r) for r in reads if r.key in names or r.how not in ("get", "pop"))
    handed = handed_names(names, reads)
    taken = read_names(function) | bound_names(function)
    return apart and not renamed and free.isdisjoint(taken) and given.isdisjoint(handed)


def packed_of(callers: Callers, source: str, home: ast.Module, function: Method, arg: ast.arg) -> Packed | None:
    alone, spread, reads = packed_uses(function, arg)
    if not alone:
        return None
    called = called_as(home, function)
    if arg is function.args.vararg:
        given = [call for _, call in callers.calls(function, called)]
        lent = any(handed_over(tree, called) for tree in callers.trees)
        owned = bool(callers.owner(function))
        apart = not reads and callers.alone(function, called) and not lent and not fills_places(function, given, owned)
        return Packed(function, arg, spread, {}, Written((), (), {})) if apart else None
    names = callers.passed(function, arg)
    if names is None or not free_to_name(function, spread, names, reads):
        return None
    written = written_reads(source, source_lines(source), reads, names)
    return None if written is None else Packed(function, arg, spread, names, written)


def taken_out(lines: list[str], before: list[Position], first: Position, last: Position) -> Edit | None:
    if not before:
        after = COMMA.match(lines[last[0] - 1].encode(), last[1])
        return Edit(Span(*first, last[0], after.end() if after else last[1]), "")
    previous = max(before)
    return Edit(Span(*previous, *last), "") if between(lines, previous, first).strip() == "," else None


def signature_edit(lines: list[str], packed: Packed, text: str) -> Edit | None:
    args, arg = packed.function.args, packed.arg
    stars = 1 if arg is args.vararg else 2
    first, last = (arg.lineno, arg.col_offset - stars), end_of(arg)
    if between(lines, first, start(arg)) != "*" * stars:
        return None
    if text or (arg is args.vararg and args.kwonlyargs):
        named_only = "" if args.vararg is not None or args.kwonlyargs else "*, "
        return Edit(Span(*first, *last), f"{named_only}{text}" if text else "*")
    parts = [*args.defaults, *(d for d in args.kw_defaults if d is not None)]
    held = [*(end(d) for d in parts), *(end_of(a) for a in own_parameters(args) if a is not arg)]
    return taken_out(lines, [p for p in held if p <= first], first, last)


def end_of(arg: ast.arg) -> Position:
    return arg.end_lineno or arg.lineno, arg.end_col_offset or arg.col_offset


def call_edit(lines: list[str], spread: Spread, names: tuple[str, ...]) -> Edit | None:
    if names:
        return Edit(Span(*spread.first, *end(spread.value)), ", ".join(f"{name}={name}" for name in names))
    given = [*(end(a) for a in spread.call.args), *(end(k.value) for k in spread.call.keywords)]
    return taken_out(lines, [p for p in given if p <= spread.first], spread.first, end(spread.value))


def packed_edits(source: str, packed: Packed, text: str) -> tuple[Edit, ...] | None:
    lines = source_lines(source)
    signature = signature_edit(lines, packed, text)
    call = None if packed.spread is None else call_edit(lines, packed.spread, packed.written.handed)
    if signature is None or (packed.spread is not None and call is None):
        return None
    return (signature, *packed.written.edits, *([] if call is None else [call]))
