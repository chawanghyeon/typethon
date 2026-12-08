import ast
from abc import ABC, abstractmethod

from typethon.program import Bindings, Class, Func, Keyed, Var
from typethon.types import Kind, Mode, Type


class CheckContext(ABC):
    classes: dict[str, Class]
    funcs: dict[str, Func]
    exceptions: dict[str, str]
    bindings: Bindings
    keyed: dict[ast.Call, Keyed]
    exception_reads: set[ast.Name]
    raises: dict[ast.Raise, tuple[str, ast.expr | None]]
    handling: int

    @abstractmethod
    def expr(self, e: ast.expr, expected: Type | None, use: Mode) -> Type: ...

    @abstractmethod
    def condition(self, test: ast.expr) -> None: ...

    @abstractmethod
    def place_type(self, e: ast.expr) -> Type: ...

    @abstractmethod
    def is_variable_place(self, e: ast.expr) -> bool: ...

    @abstractmethod
    def base_type(self, base: ast.expr) -> Type: ...

    @abstractmethod
    def variable_place(self, e: ast.expr) -> Type | None: ...

    @abstractmethod
    def unnarrowed(self, e: ast.expr) -> Type: ...

    @abstractmethod
    def current(self) -> Func: ...

    @abstractmethod
    def check_name(self, name: str, node: ast.AST) -> None: ...

    @abstractmethod
    def loop(self, body: list[ast.stmt]) -> None: ...

    @abstractmethod
    def block(self, body: list[ast.stmt]) -> None: ...

    @abstractmethod
    def stmt(self, s: ast.stmt) -> None: ...

    @abstractmethod
    def variable(self, target: ast.Name) -> tuple[Func, Var | None]: ...

    @abstractmethod
    def list_literal(self, e: ast.List | ast.Tuple, expected: Type | None) -> Type: ...

    def define_local(self, name: str, t: Type, spelling: str) -> None:
        self.current().vars[name] = Var(Kind.LOCAL, t, spelling)
