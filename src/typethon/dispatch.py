import ast

from typethon.codes import Code
from typethon.context import CheckContext
from typethon.errors import Note, error_at, error_in, help_only, span_of
from typethon.program import Func
from typethon.types import ClassT, DynT, Mode, OptT, Type, show

STANDS_IN = "a subclass object stands in for its base only with each of the base's fields at the same type"


class Dispatch(CheckContext):
    boxes: dict[ast.expr, DynT]
    views: dict[ast.expr, DynT]
    boxings: set[tuple[str, str]]
    upcasts: set[tuple[str, str]]
    virtual: dict[tuple[str, str], ast.Call]
    shown_dyn: dict[str, ast.expr]
    open_names: set[str]
    checked: set[str]

    def start_dispatch(self) -> None:
        self.boxes = {}
        self.views = {}
        self.boxings = set()
        self.upcasts = set()
        self.virtual = {}
        self.shown_dyn = {}
        self.open_names = set()

    def ancestors(self, name: str) -> list[str]:
        base = self.classes[name].base
        return [] if base is None else [base, *self.ancestors(base)]

    def stand_in(self, e: ast.expr, t: Type, expected: Type | None, use: Mode) -> Type:
        target = expected.inner if isinstance(expected, OptT) else expected
        if isinstance(t, ClassT) and isinstance(target, ClassT) and target.name in self.ancestors(t.name):
            raise error_at(
                e,
                Code.SUBCLASS_AS_BASE,
                f"`{t.name}` inherits from `{target.name}` but does not stand in for it",
                help_only(f"take `{t.name}` here, or build `{target.name}` from the fields it needs"),
            )
        if not isinstance(target, DynT) or not isinstance(t, ClassT | DynT) or t == target:
            return t
        if t.name != target.name and target.name not in self.ancestors(t.name):
            return t
        self.conform(e, t.name, target.name)
        if isinstance(t, DynT):
            self.upcasts.add((t.name, target.name))
        else:
            self.boxings.add((t.name, target.name))
        borrowed = use is not Mode.OWN and not isinstance(expected, OptT)
        (self.views if borrowed else self.boxes)[e] = target
        return target

    def conform(self, e: ast.expr, name: str, base: str) -> None:
        fields = self.classes[name].fields
        for field, t in self.classes[base].fields.items():
            if field not in fields:
                problem = f"it has no field `{field}`"
            elif fields[field] != t:
                problem = f"its field `{field}` is {show(fields[field])}, not {show(t)}"
            else:
                continue
            raise error_at(
                e, Code.SUBCLASS_AS_BASE, f"`{name}` cannot stand in for `{base}`: {problem}", help_only(STANDS_IN)
            )

    def conforming(self, base: str) -> set[str]:
        found = {name for name, target in self.boxings if target == base}
        for source, target in self.upcasts:
            if target == base and source != base:
                found |= self.conforming(source)
        return found

    def virtual_call(self, e: ast.Call, f: ast.Attribute, callee: Func, recv: DynT) -> None:
        if callee.params[0].mode is Mode.OWN:
            raise error_at(
                f,
                Code.INVALID_CALL,
                f"`{f.attr}` takes its object as `own`, which a `{recv.name}` that may hold any subclass cannot give",
                help_only(f"take `self` as read or inout in `{callee.name}`"),
            )
        self.virtual.setdefault((recv.name, f.attr), e)

    def dispatched(self) -> list[Func]:
        names = [f"{x}.{m}" for (base, m) in self.virtual for x in sorted(self.conforming(base) | {base})]
        return [self.funcs[n] for n in dict.fromkeys(names) if n in self.funcs and n not in self.checked]

    def check_dispatch(self) -> None:
        for (base, m), call in self.virtual.items():
            want = self.funcs[f"{base}.{m}"]
            for name in sorted(self.conforming(base)):
                got = self.funcs.get(f"{name}.{m}")
                if got is not None and got.signature != want.signature:
                    note = Note(span_of(got.node), f"`{name}.{m}` is declared here")
                    message = (
                        f"`{name}.{m}` takes or returns other types than `{base}.{m}`, "
                        f"so a call on `{base}` cannot reach it"
                    )
                    raise error_in(span_of(call), Code.SUBCLASS_AS_BASE, message, (note,))
        for base, node in self.shown_dyn.items():
            plain = sorted(n for n in self.conforming(base) if not self.classes[n].dataclass)
            if plain:
                raise error_at(
                    node,
                    Code.INVALID_ARGUMENT_TYPE,
                    f"`{base}` here may hold a `{plain[0]}`, which has no `@dataclass` of its own, "
                    "so CPython shows and compares only the fields it inherits",
                    help_only(f"add `@dataclass` to `{plain[0]}`"),
                )
