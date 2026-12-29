import ast
from dataclasses import dataclass, field
from typing import Protocol

from typethon.diagnostics.errors import Diagnostics
from typethon.middle.exceptions import Exceptions
from typethon.middle.function_names import INIT
from typethon.middle.library import Libraries
from typethon.middle.program import Enumeration
from typethon.middle.typed_keys import TypedDecl
from typethon.middle.types import PRIMS
from typethon.syntax.astutil import placed
from typethon.validate.class_shape import Constant, base_name, class_bases
from typethon.validate.exception_classes import Thrown
from typethon.validate.markers import Markers
from typethon.validate.shared_attributes import Shared


class Table(Protocol):
    def __contains__(self, name: object, /) -> bool: ...

    def __delitem__(self, name: str, /) -> None: ...


def forget_names(tables: tuple[Table, ...], names: set[str]) -> None:
    for table in tables:
        for name in names:
            if name in table:
                del table[name]


@dataclass
class Module:
    classes: list[ast.ClassDef]
    funcs: list[ast.FunctionDef]
    constants: dict[str, Constant]
    values: dict[str, ast.stmt] = field(default_factory=dict)
    setup: list[tuple[int, ast.stmt]] = field(default_factory=list)
    rebound: set[str] = field(default_factory=set)
    guard: ast.stmt | None = None
    imported: set[str] = field(default_factory=set)
    module_names: set[str] = field(default_factory=set)
    brought: frozenset[str] = frozenset()
    exports: list[str] | None = None
    listings: dict[int | None, list[str]] = field(default_factory=dict)
    asked: set[str] = field(default_factory=set)
    exceptions: list[ast.ClassDef] = field(default_factory=list)
    thrown: Thrown = field(default_factory=Thrown)
    postponed: bool = False
    executable: bool = True
    enums: dict[str, Enumeration] = field(default_factory=dict)
    records: dict[str, ast.ClassDef] = field(default_factory=dict)
    type_vars: dict[str, ast.Assign] = field(default_factory=dict)
    generic_classes: dict[str, tuple[str, ...]] = field(default_factory=dict)
    attributes: set[str] = field(default_factory=set)
    aliases: dict[str, ast.expr] = field(default_factory=dict)
    new_types: dict[str, ast.Call] = field(default_factory=dict)
    markers: Markers = field(default_factory=Markers)
    async_entry: bool = False
    libraries: Libraries = field(default_factory=Libraries)
    shared: Shared = field(default_factory=dict)
    makers: dict[str, str] = field(default_factory=dict)
    called: set[str] = field(default_factory=set)
    typed_dicts: dict[str, TypedDecl] = field(default_factory=dict)
    refused: set[str] = field(default_factory=set)
    mentioned: set[str] = field(default_factory=set)

    def bases(self) -> Exceptions:
        own = {node.name: base_name(node) for node in self.exceptions} | self.thrown.bases
        others = {node.name: tuple(class_bases(node)[1:]) for node in self.exceptions}
        return Exceptions(own, self.libraries.exceptions, others | self.thrown.beside)

    def definitions(self) -> set[str]:
        named = {f.name for f in self.funcs} | {c.name for c in self.classes} | set(self.enums) | set(self.records)
        return named | set(self.type_vars)

    def unchanging(self) -> set[str]:
        return {*self.enums, *self.libraries.origins, *self.libraries.distinct}

    def type_names(self) -> set[str]:
        return set(self.aliases) | set(self.new_types)

    def known_types(self) -> set[str]:
        given = {name for name in self.libraries.scoped_types if self.libraries.scoped_type(name, self.brought)}
        return {*PRIMS, *self.libraries.types, *self.libraries.hidden, *given, *self.definitions(), *self.type_names()}

    def settle(self, errors: Diagnostics) -> set[str]:
        errors.drop_failed()
        held = [*self.named(), *self.values.items(), *self.type_vars.items()]
        left = set(errors.survivors([node for _, node in held]))
        alive = {name for name, node in held if node in left}
        lost = errors.gone.union(name for name, _ in held) - alive
        self.classes = [node for node in self.classes if node in left]
        self.funcs = [node for node in self.funcs if node in left or node.name == INIT]
        self.exceptions = [node for node in self.exceptions if node in left]
        self.exports = None if "__all__" in lost else self.exports
        forget_names((self.constants, self.values, self.aliases, self.new_types), lost)
        forget_names((self.enums, self.records, self.type_vars, self.generic_classes, self.thrown.bases), lost)
        forget_names((self.markers.abstract, self.markers.implements), lost)
        for init in [func for func in self.funcs if func.name == INIT]:
            init.body = errors.survivors(init.body) or [placed(ast.Pass(), init)]
        return lost

    def in_order(self, body: list[ast.stmt]) -> None:
        places = {node: position for position, node in enumerate(body)}
        for nodes in (self.classes, self.funcs, self.exceptions):
            nodes.sort(key=lambda node: places.get(node, len(places)))

    def named(self) -> list[tuple[str, ast.stmt]]:
        funcs = [func for func in self.funcs if func.name != INIT]
        enums = [enum.node for enum in self.enums.values()]
        return [(n.name, n) for n in (*self.classes, *funcs, *self.exceptions, *enums, *self.records.values())]
