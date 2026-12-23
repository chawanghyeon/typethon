import ast

from typethon.diagnostics.errors import Code, InternalError, error_at
from typethon.lowering.builtin_lowering import NATIVES as CORE
from typethon.middle.library import Libraries
from typethon.middle.natives import PREFIX, lookup
from typethon.middle.program import CallTarget, DerivedFn, Func, Inline, Intrinsic
from typethon.middle.types import Mode, OpaqueT, ParamT, Type, show
from typethon.syntax.astutil import calls_hidden, dotted_name
from typethon.typeck.context import CheckContext
from typethon.validate.syntax import Module, missing_module


class NativeCalls(CheckContext):
    calls: dict[ast.Call, CallTarget]
    libraries: Libraries
    module: Module

    def is_native_call(self, e: ast.Call) -> bool:
        return calls_hidden(e, PREFIX)

    def native_call(self, e: ast.Call, expected: Type | None) -> Type:
        assert isinstance(e.func, ast.Name)
        name = e.func.id.removeprefix(PREFIX)
        derived = self.libraries.derived.get(name)
        if derived is not None and derived.check is not None:
            return derived.check(self, e, expected)
        natives = CORE if name in CORE else self.libraries.natives
        overloads = natives.get(name)
        if overloads is None:
            raise InternalError(f"the compiler wrote a call of `{name}`, which no native function stands for")
        types = self.args(e, [(None, Mode.READ)] * len(overloads[0].params), name)
        if any(isinstance(t, ParamT) for t in types):
            return overloads[0].result
        found = lookup(natives, name, types)
        if found is None:
            shown = ", ".join(show(t) for t in types)
            raise error_at(
                e, Code.INVALID_ARGUMENT_TYPE, f"this function of the standard library does not take ({shown})"
            )
        return self.extern(e, found)

    def derive(self, e: ast.Call, name: str) -> None:
        self.calls[e] = DerivedFn(name)

    def lend_receiver(self, e: ast.Call) -> None:
        assert isinstance(e.func, ast.Attribute)
        self.receive(e.func.value, self.base_type(e.func.value), Mode.READ)

    def template(self, e: ast.Call, c: str) -> None:
        self.calls[e] = Inline(c)

    def local(self, name: str) -> bool:
        return name in self.current().vars

    @property
    def executable(self) -> bool:
        return self.module.executable

    def rounded(self, e: ast.Call, name: str) -> Type:
        self.calls[e] = Intrinsic(name)
        return self.builtin(e, name)

    def module_path(self, f: ast.Attribute) -> str | None:
        path = dotted_name(f)
        root = "" if path is None else path.partition(".")[0]
        known = (self.current().vars, self.classes, self.funcs, self.enums, self.module.constants, self.module.temporal)
        return path if root in self.libraries.whole and all(root not in names for names in known) else None

    def module_call(self, e: ast.Call, f: ast.Attribute, path: str) -> Type:
        if path.partition(".")[0] not in self.module.imported:
            raise missing_module(f, path)
        derived, count = self.libraries.derived, len(e.args) + len(e.keywords)
        found = derived.get(f"{path}/{count}") or derived.get(path)
        if found is None or found.check is None:
            why = self.libraries.refused.get(path)
            message = f"`{path}` is not supported here" + (f": {why}" if why else "")
            raise error_at(f, Code.UNRESOLVED_IMPORT, message)
        return found.check(self, e, self.hints.get(e))

    def library_call(self, e: ast.Call, name: str) -> Type | None:
        check = self.libraries.functions.get(name)
        return None if check is None else check(self, e, None)

    def library_method(self, e: ast.Call, name: str, recv: Type, callee: Func | None) -> Type | None:
        known = f"{recv.name}.{name}" if isinstance(recv, OpaqueT) else callee.name if callee is not None else ""
        check = self.libraries.methods.get(known)
        return None if check is None else check(self, e, self.hints.get(e))

    def prepare_arguments(self, e: ast.Call, callee: Func) -> None:
        prepare = self.libraries.prepare.get(callee.name)
        if prepare is not None:
            prepare(e)
