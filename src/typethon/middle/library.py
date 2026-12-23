import ast
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from functools import cached_property
from typing import Protocol

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at
from typethon.middle.natives import Natives
from typethon.middle.types import Mode, OpaqueT, Type, show

ErrorNumber = Callable[[str], str]


class Site(Protocol):
    arguments: dict[ast.Call, list[ast.expr]]

    def args(self, e: ast.Call, expected: list[tuple[Type | None, Mode]], what: str) -> list[Type]: ...

    def arity(self, e: ast.Call, given: list[ast.expr], count: int | tuple[int, ...], what: str) -> None: ...

    def keyword_values(
        self, e: ast.Call, names: list[str], what: str, positional: int | None = None
    ) -> dict[str, ast.expr]: ...

    def lend_receiver(self, e: ast.Call) -> None: ...

    def local(self, name: str) -> bool: ...

    def template(self, e: ast.Call, c: str) -> None: ...

    def derive(self, e: ast.Call, name: str) -> None: ...


@dataclass(frozen=True)
class DerivedCall:
    types: Sequence[Type]
    result: Type
    args: Sequence[str]
    line: int


@dataclass(frozen=True)
class CText:
    call: str
    definitions: tuple[str, ...] = ()


def one_argument(site: Site, e: ast.Call, result: OpaqueT, made: Mapping[Type, str], taken: str) -> Type:
    name = result.name
    (t,) = site.args(e, [(None, Mode.READ)], f"`{name}`")
    if t not in made:
        raise error_at(e, Code.INVALID_ARGUMENT_TYPE, f"`{name}` takes {taken}, got {show(t)}")
    site.template(e, made[t])
    return result


CallCheck = Callable[[Site, ast.Call, Type | None], Type]


@dataclass(frozen=True)
class Derived:
    emit: Callable[[DerivedCall], CText]
    check: CallCheck | None = None


@dataclass(frozen=True)
class Library:
    name: str
    natives: Natives = field(default_factory=dict)
    derived: Mapping[str, Derived] = field(default_factory=dict)
    methods: Mapping[str, CallCheck] = field(default_factory=dict)
    prepare: Mapping[str, Callable[[ast.Call], None]] = field(default_factory=dict)
    functions: Mapping[str, CallCheck] = field(default_factory=dict)
    types: tuple[OpaqueT, ...] = ()
    names: frozenset[str] = frozenset()
    headers: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    runtime: Callable[[ErrorNumber], list[str]] | None = None


@dataclass(frozen=True)
class Libraries:
    known: tuple[Library, ...] = ()

    @cached_property
    def natives(self) -> Natives:
        return {name: found for library in self.known for name, found in library.natives.items()}

    @cached_property
    def derived(self) -> Mapping[str, Derived]:
        return {name: found for library in self.known for name, found in library.derived.items()}

    @cached_property
    def methods(self) -> Mapping[str, CallCheck]:
        return {name: found for library in self.known for name, found in library.methods.items()}

    @cached_property
    def prepare(self) -> Mapping[str, Callable[[ast.Call], None]]:
        return {name: found for library in self.known for name, found in library.prepare.items()}

    @cached_property
    def functions(self) -> Mapping[str, CallCheck]:
        return {name: found for library in self.known for name, found in library.functions.items()}

    @cached_property
    def types(self) -> Mapping[str, OpaqueT]:
        return {t.name: t for library in self.known for t in library.types}

    @cached_property
    def modules(self) -> frozenset[str]:
        return frozenset(library.name for library in self.known if library.names)

    @cached_property
    def imports(self) -> Mapping[str, str]:
        return {name: library.name for library in self.known for name in library.names}

    def headers(self, text: str) -> list[str]:
        files = [item for library in self.known for item in library.headers.items()]
        return [name for name, marks in files if any(mark in text for mark in marks)]

    def runtime(self, used: set[str], number: ErrorNumber) -> list[str]:
        return [
            part
            for library in self.known
            if library.name in used and library.runtime is not None
            for part in library.runtime(number)
        ]
