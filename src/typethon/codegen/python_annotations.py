from collections.abc import Container, Iterable, Mapping

from typethon.codegen.exports import outside_name, twin_of, twins_of
from typethon.codegen.python_values import refined_header
from typethon.middle.program import Program
from typethon.middle.types import (
    NONE,
    PRIMS,
    BoxFnT,
    ClassT,
    CoroT,
    DynT,
    EnumT,
    FnT,
    IterT,
    Mode,
    NamedT,
    NewT,
    PythonTwin,
    Type,
    components,
    diverges,
    held_function,
)

IMPORTED = ("Callable", "Literal", "NewType", "NoReturn")


def parts_in(t: Type) -> list[Type]:
    inside = [] if isinstance(t, NamedT) else components(held_function(t))
    return [t, *(found for part in inside for found in parts_in(part))]


def all_parts(types: Iterable[Type]) -> list[Type]:
    return [part for t in types for part in parts_in(t)]


def class_names(types: Iterable[Type]) -> list[str]:
    held = [t for t in all_parts(types) if isinstance(t, ClassT | DynT | EnumT | NamedT) and twin_of(t) is None]
    return list(dict.fromkeys(t.name for t in held))


def nameable(t: Type, known: Container[str]) -> bool:
    if twin_of(t) is not None:
        return True
    if isinstance(t, ClassT | DynT | EnumT | NamedT):
        return t.name in known
    function = held_function(t)
    if isinstance(t, CoroT) or (isinstance(function, BoxFnT) and any(m is not Mode.READ for m in function.sig.modes)):
        return False
    inside = components(function)
    return all(nameable(part, known) for part in inside) if inside else t in (NONE, *PRIMS.values())


def clashes(prog: Program, own: Iterable[str], types: list[Type]) -> bool:
    parts = all_parts(types)
    labels = [part.label for part in parts if isinstance(part, NewT) and part.twin is None]
    outside = {*IMPORTED, *labels, *(twin.name for _, twin in twins_of(parts))}
    shown = [prog.renames.get(name, name) for name in {*own, *class_names(types)}]
    return len({*shown}) < len(shown) or any(prog.renames.get(name, name) in shown for name in outside)


def known_to(types: list[Type], objects: Mapping[str, str]) -> str:
    rows = "".join(f'{{"{name}", {objects[name]}}}, ' for name in class_names(types) if name in objects)
    return f"(const tt_py_known[]){{{rows}{{NULL, NULL}}}}"


def outside_imports(
    types: Iterable[Type], twins: list[tuple[Type, PythonTwin]], given: Iterable[IterT] = ()
) -> list[str]:
    abstract = ["Callable"] if any(isinstance(t, FnT | BoxFnT) for t in types) else []
    abstract += sorted({"Iterator" if t.result == NONE else "Generator" for t in given})
    diverging = any(isinstance(t, FnT | BoxFnT) and diverges(t) for t in types)
    return [
        *([f"from collections.abc import {', '.join(abstract)}"] if abstract else []),
        *sorted({f"from {twin.module} import {twin.name}" for _, twin in twins}),
        *(["from typing import NoReturn"] if diverging else []),
    ]


def names_read(types: list[Type]) -> list[str]:
    parts = all_parts(types)
    return [*outside_imports(parts, twins_of(parts)), *refined_header(types)]


class Annotations:
    def __init__(self, known: Container[str], postponed: bool) -> None:
        self.known, self.postponed = known, postponed
        self.count = 0
        self.lines: list[str] = []

    def bound(self, text: str) -> str:
        self.count += 1
        self.lines.append(f"made__{self.count} = {text}")
        return f"made__{self.count}"

    def field(self, t: Type) -> str:
        text = outside_name(t)
        return text if self.postponed else self.bound(text if nameable(t, self.known) else repr(text))

    def constant(self, t: Type | None) -> str:
        text = "ClassVar" if t is None else f"ClassVar[{outside_name(t)}]"
        return repr(text) if self.postponed else self.bound(f"made__{text}")

    def taken(self) -> list[str]:
        lines, self.lines = self.lines, []
        return lines
