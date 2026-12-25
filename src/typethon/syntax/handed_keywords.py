import ast
import re
from collections.abc import Iterator
from dataclasses import dataclass

from typethon.diagnostics.errors import Edit, Span, source_lines
from typethon.syntax.annotation_parts import last_name, name_of
from typethon.syntax.calls import called_name, calls_within
from typethon.syntax.declarations import classes_by_name, decorated_by
from typethon.syntax.expressions import named
from typethon.syntax.names import is_dunder, read_names
from typethon.syntax.rebinding import Position, end, mentions, outside_texts, start
from typethon.syntax.scope_renames import called_as, handed_over
from typethon.syntax.scopes import bound_names, own_parameters
from typethon.syntax.statements import assigned_name, assigned_value
from typethon.syntax.walk import walk

Method = ast.FunctionDef | ast.AsyncFunctionDef
Passed = dict[str, bool]
COMMA = re.compile(rb"\s*,\s*")
SHARES_CLASS = {"staticmethod", "classmethod"}
PLAIN_BASES = {"object", "ABC", "Protocol", "Generic"}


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


def spreads(call: ast.Call) -> list[Spread]:
    keys = [Spread(call, (k.lineno, k.col_offset), k.value) for k in call.keywords if k.arg is None]
    return [*keys, *(Spread(call, start(a), a.value) for a in call.args if isinstance(a, ast.Starred))]


def every_function(trees: list[ast.Module]) -> list[Method]:
    return [n for tree in trees for n in walk(tree) if isinstance(n, Method)]


def sole_spread(function: Method, arg: ast.arg) -> tuple[bool, Spread | None]:
    uses = [n for s in function.body for n in mentions(s, arg.arg)]
    outside = {n for s in function.body for n in outside_texts(s)}
    held = [s for call in calls_within(function) if call in outside for s in spreads(call) if s.value in uses]
    return len(uses) == len(held) < 2, held[0] if held else None


def noted(nodes: list[ast.AST]) -> set[ast.AST]:
    held = [getattr(n, part, None) for n in nodes for part in ("annotation", "returns")]
    return {n for note in held if isinstance(note, ast.expr) for n in walk(note)}


def remade(cls: ast.ClassDef) -> bool:
    calls = calls_within(cls)
    return any(called_name(c) == "cls" or called_name(c.func) == "type" for c in calls)


class Callers:
    def __init__(self, trees: list[ast.Module]) -> None:
        self.trees = trees
        self.functions = every_function(trees)
        self.classes = {name: cls for tree in trees for name, cls in classes_by_name(walk(tree)).items()}
        self.seen: set[str] = set()

    def home(self, function: Method) -> ast.Module:
        return next(tree for tree in self.trees if any(n is function for n in walk(tree)))

    def owner(self, function: Method) -> str:
        return next((name for name, cls in self.classes.items() if function in cls.body), "")

    def alone(self, function: Method, called: str) -> bool:
        marks, owner = {last_name(d) for d in function.decorator_list}, self.owner(function)
        if function.name == "__init__":
            made_by_name = owner in self.classes and not remade(self.classes[owner])
            return not marks and made_by_name and not self.kept(called, True)
        same = sum(f.name == function.name for f in self.functions)
        plain = marks <= SHARES_CLASS and not is_dunder(function.name)
        return same == 1 and plain and self.in_program(owner) and not self.kept(called, False)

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

    def certain(self, tree: ast.Module, call: ast.Call, owner: str) -> bool:
        if isinstance(call.func, ast.Name):
            return True
        base = call.func.value if isinstance(call.func, ast.Attribute) else None
        return called_name(base or call) == owner or named(base, self.holds(tree, owner))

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
            if outer is None or arg is None or not sole_spread(outer, arg)[0]:
                return None
            found = self.passed(outer, arg)
            if found is None:
                return None
            names |= dict.fromkeys(found, False)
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
    trees = [ast.parse(text) for text in texts]
    callers = Callers(trees)
    home = trees[texts.index(source)]
    for function in every_function([home]):
        for arg in (function.args.vararg, function.args.kwarg):
            if arg is not None and start(arg) == place:
                return packed_of(callers, home, function, arg)
    return None


def free_to_name(function: Method, spread: Spread | None, names: Passed) -> bool:
    given = set() if spread is None else {k.arg for k in spread.call.keywords}
    return names.keys().isdisjoint(read_names(function) | bound_names(function) | given)


def packed_of(callers: Callers, home: ast.Module, function: Method, arg: ast.arg) -> Packed | None:
    alone, spread = sole_spread(function, arg)
    if not alone:
        return None
    called = called_as(home, function)
    if arg is function.args.vararg:
        given = [call for _, call in callers.calls(function, called)]
        lent = any(handed_over(tree, called) for tree in callers.trees)
        owned = bool(callers.owner(function))
        apart = callers.alone(function, called) and not lent and not fills_places(function, given, owned)
        return Packed(function, arg, spread, {}) if apart else None
    names = callers.passed(function, arg)
    return None if names is None or not free_to_name(function, spread, names) else Packed(function, arg, spread, names)


def between(lines: list[str], first: Position, last: Position) -> str:
    held = [line.encode() for line in lines[first[0] - 1 : last[0]]]
    held[-1] = held[-1][: last[1]]
    held[0] = held[0][first[1] :]
    return b"\n".join(held).decode()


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


def call_edit(lines: list[str], spread: Spread, names: Passed) -> Edit | None:
    if names:
        return Edit(Span(*spread.first, *end(spread.value)), ", ".join(f"{name}={name}" for name in names))
    given = [*(end(a) for a in spread.call.args), *(end(k.value) for k in spread.call.keywords)]
    return taken_out(lines, [p for p in given if p <= spread.first], spread.first, end(spread.value))


def packed_edits(source: str, packed: Packed, text: str) -> tuple[Edit, ...] | None:
    lines = source_lines(source)
    signature = signature_edit(lines, packed, text)
    call = None if packed.spread is None else call_edit(lines, packed.spread, packed.names)
    if signature is None or (packed.spread is not None and call is None):
        return None
    return (signature,) if call is None else (signature, call)
