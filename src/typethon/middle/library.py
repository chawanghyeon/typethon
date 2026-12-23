import ast
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from functools import cached_property
from typing import Protocol

from typethon.middle.natives import Natives
from typethon.middle.types import Mode, Type

ErrorNumber = Callable[[str], str]


class Site(Protocol):
    arguments: dict[ast.Call, list[ast.expr]]

    def args(self, e: ast.Call, expected: list[tuple[Type | None, Mode]], what: str) -> list[Type]: ...

    def arity(self, e: ast.Call, given: list[ast.expr], count: int | tuple[int, ...], what: str) -> None: ...

    def lend_receiver(self, e: ast.Call) -> None: ...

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

    def runtime(self, used: set[str], number: ErrorNumber) -> list[str]:
        return [
            part
            for library in self.known
            if library.name in used and library.runtime is not None
            for part in library.runtime(number)
        ]
