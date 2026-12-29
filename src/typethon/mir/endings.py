from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, Diagnostics, Fix, Note, Span, error_in, help_only
from typethon.middle.function_names import starts
from typethon.middle.program import Program
from typethon.middle.special import family, reached_types
from typethon.middle.types import (
    ClassT,
    DictT,
    DynT,
    Kind,
    ListT,
    OptT,
    SetT,
    TaskT,
    Type,
    UnionT,
    embedded,
    holds_loans,
    show,
)
from typethon.mir.body import Body, Drop, LocalDecl, Resume, Statement, nodes, span_of_node
from typethon.mir.chains import chain_to_effect
from typethon.mir.summaries import Effect, Summaries

EMPTIED = ListT | DictT | SetT | OptT
IN_A_FIELD = "keep what `__del__` needs in a field of its object"


def module_values(body: Body) -> list[LocalDecl]:
    return [d for d in reversed(body.locals) if d.kind is Kind.GLOBAL and d.owns_heap]


def built_at(body: Body, name: str) -> Span:
    built = (n for n in nodes(body) if n.written is not None and body.locals[n.written.local].text == name)
    return next(map(span_of_node, built), body.span)


def way_out(name: str, t: Type) -> Fix:
    if holds_loans(t) or isinstance(t, EMPTIED):
        return help_only(IN_A_FIELD)
    optional = f"give `{name}` the type `{show(t)} | None`, so that a `__del__` that runs then finds `None`"
    return help_only(f"{optional}, or {IN_A_FIELD}")


class Endings:
    def __init__(self, prog: Program, body: Body, summaries: Summaries) -> None:
        self.prog, self.body, self.summaries = prog, body, summaries
        self.types = {d.text: d.ty for d in module_values(body)}
        names = [*self.types]
        self.lent = {name: {*names[at:]} for at, name in enumerate(names, 1) if holds_loans(self.types[name])}
        self.used = {name: self.touched([t]) | self.lent.get(name, set()) for name, t in self.types.items()}

    def run_by(self, types: list[Type]) -> list[str]:
        parts = [part for t in types for part in reached_types(self.prog.classes, t)]
        results = [part.result for part in parts if isinstance(part, TaskT)]
        return [*self.summaries.resumed(types), *(f for t in [*types, *results] for f in self.summaries.finalizers(t))]

    def effect(self, types: list[Type]) -> Effect:
        return self.summaries.union(self.summaries.reached_calls(self.run_by(types)))

    def touched(self, types: list[Type]) -> set[str]:
        effect = self.effect(types)
        return effect.reads | effect.writes

    def parts(self, t: Type) -> list[Type]:
        if isinstance(t, OptT | UnionT):
            return [part for held in embedded(t) for part in self.parts(held)]
        if not isinstance(t, ClassT | DynT):
            return [t]
        kinds = [self.prog.classes[name] for name in family(self.prog.classes, t) if name in self.prog.classes]
        return [held for kind in kinds for held in kind.fields.values()]

    def changed(self, name: str) -> bool:
        return name in self.effect([self.types[name]]).writes

    def broken(self, name: str) -> bool:
        return self.changed(name) or name in self.touched(self.parts(self.types[name]))

    def empties(self, name: str, left: list[str]) -> bool:
        lent = any(name in self.lent.get(other, ()) for other in left)
        return isinstance(self.types[name], EMPTIED) and not lent

    def reader(self, name: str, left: list[str]) -> str | None:
        return next((other for other in left if other != name and name in self.used[other]), None)

    def circle(self, left: list[str]) -> list[str]:
        name, seen = left[0], list[str]()
        while name not in seen:
            seen.append(name)
            name = self.reader(name, left) or name
        return seen[seen.index(name) :]

    def order(self, errors: Diagnostics) -> list[str]:
        left, found = [*self.types], list[str]()
        while left:
            free = next((name for name in left if self.reader(name, left) is None), None)
            circle = self.circle(left) if free is None else [free]
            name = min(circle, key=lambda held: (not self.empties(held, left), not self.broken(held)))
            if len(circle) > 1 or self.broken(name):
                if self.empties(name, left):
                    self.prog.emptied.add(name)
                else:
                    errors.record(self.circular(circle) if len(circle) > 1 else self.used_by_itself(name))
            found.append(name)
            left.remove(name)
        return found

    def path(self, types: list[Type], name: str) -> tuple[Note, ...]:
        changed = name in self.effect(types).writes
        act = f"{'changes' if changed else 'reads'} `{name}`"
        return chain_to_effect(
            self.summaries, self.run_by(types), act, lambda e: name in (e.writes if changed else e.reads)
        )

    def used_by_itself(self, name: str) -> CompileError:
        t, changed = self.types[name], self.changed(name)
        message = (
            f"when the program ends, the end of the module value `{name}` runs a `__del__` that may "
            f"{'change' if changed else 'read'} `{name}` itself"
        )
        notes = self.path([t] if changed else self.parts(t), name)
        return error_in(built_at(self.body, name), Code.BORROW_CONFLICT, message, notes, way_out(name, t))

    def circular(self, circle: list[str]) -> CompileError:
        first, readers = circle[0], [*circle[1:], circle[0]]
        shown = " and ".join(f"`{name}`" for name in circle)
        message = (
            f"when the program ends, none of the module values {shown} can end first, because the end of another "
            "may still read it"
        )
        paths = [self.path([self.types[by]], name) for name, by in zip(circle, readers, strict=True)]
        notes = tuple(dict.fromkeys(note for path in paths for note in path))
        where = built_at(self.body, first)
        return error_in(where, Code.BORROW_CONFLICT, message, notes, way_out(first, self.types[first]))


def ends_value(body: Body, s: Statement) -> bool:
    return isinstance(s, Drop) and body.locals[s.place.local].kind is Kind.GLOBAL


def leave_at_failure(body: Body) -> None:
    for block in body.blocks:
        if isinstance(block.terminator, Resume):
            block.statements = [s for s in block.statements if not ends_value(body, s)]


def order_endings(prog: Program, bodies: list[Body], known: Summaries, errors: Diagnostics) -> None:
    body = next((b for b in bodies if starts(b.name)), None)
    if body is None:
        return
    finalizes = any(name.endswith(".__del__") for name in prog.funcs)
    if not finalizes and not any(holds_loans(d.ty) for d in module_values(body)):
        return
    whole = len(known.bodies) == len(bodies)
    endings = Endings(prog, body, known if whole else Summaries(prog, bodies))
    order = endings.order(errors)
    if prog.emptied or order != [*endings.types]:
        prog.ending = {name: at for at, name in enumerate(order)}
        leave_at_failure(body)
