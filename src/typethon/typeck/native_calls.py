import ast
from collections.abc import Mapping

from typethon.diagnostics.errors import Code, InternalError, error_at, help_only
from typethon.lowering.builtin_lowering import NATIVES as CORE
from typethon.middle.library import ANY_METHOD, Libraries
from typethon.middle.natives import COPIED, PREFIX, lookup
from typethon.middle.program import CallTarget, DerivedFn, Func, Inline, Intrinsic, Once
from typethon.middle.types import JSONV, Mode, OpaqueT, ParamT, Type, show
from typethon.syntax.astutil import access_path, calls_hidden, dotted_name, loaded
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
        if e.func.id == COPIED:
            return self.copied_value(e)
        rewritten = self.libraries.functions.get(e.func.id)
        if rewritten is not None:
            return rewritten(self, e, expected)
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
        return self.named_here(self.extern(e, found))

    def copied_value(self, e: ast.Call) -> Type:
        shape = None if self.any_held(e.args[0]) is None else JSONV
        [t] = self.args(e, [(shape, Mode.READ)], "copy")
        self.calls[e] = Intrinsic.COPY
        return t

    def derive(self, e: ast.Call, name: str, *given: int, types: tuple[Type, ...] = ()) -> None:
        self.calls[e] = DerivedFn(name, given, types, self.libraries.derived[name].runs)

    def lend_receiver(self, e: ast.Call) -> None:
        assert isinstance(e.func, ast.Attribute)
        self.receive(e.func.value, self.types[e.func.value], Mode.READ)

    def read_twice(self, e: ast.expr) -> ast.expr:
        return self.bindings.copied(e)

    def template(self, e: ast.Call, c: str) -> None:
        self.calls[e] = Inline(c)

    def local(self, name: str) -> bool:
        return name in self.current().vars

    def call_instead(self, e: ast.Call, name: str, args: list[ast.expr], keywords: list[ast.keyword]) -> Type:
        e.func, e.args, e.keywords = loaded(name, e.func), args, keywords
        return self.native_call(e, None) if self.is_native_call(e) else self.call(e)

    def called_instead(self, e: ast.Call, callee: Func, args: list[ast.expr], what: str) -> Type:
        e.func, e.args = loaded(callee.name, e.func), args
        return self.invoke(e, callee, callee.params, what)

    def annotation(self, e: ast.expr) -> Type:
        return self.resolve(e)

    def is_function(self, name: str) -> bool:
        return name in self.funcs

    def named_class(self, e: ast.expr) -> str | None:
        return e.id if isinstance(e, ast.Name) and e.id in self.classes and not self.local(e.id) else None

    def dataclass_fields(self, name: str) -> Mapping[str, Type] | None:
        found = self.classes.get(name)
        return found.fields if found is not None and found.dataclass else None

    def is_model(self, name: str) -> bool:
        return name in self.module.model_names

    def work_out_once(self, e: ast.Call, place: ast.expr, again: list[ast.expr]) -> None:
        if any(part in self.rewrites for part in access_path(place)):
            self.once[e] = Once([(place, *again)])

    @property
    def executable(self) -> bool:
        return self.module.executable

    def rounded(self, e: ast.Call, name: str) -> Type:
        self.intrinsic(e, name)
        return self.builtin(e, name)

    def intrinsic(self, e: ast.Call, name: str) -> None:
        self.calls[e] = Intrinsic(name)

    def module_path(self, f: ast.Attribute) -> str | None:
        path = dotted_name(f)
        root = "" if path is None else path.partition(".")[0]
        known = (self.current().vars, self.classes, self.funcs, self.enums, self.module.constants, self.module.brought)
        return path if root in self.libraries.whole and all(root not in names for names in known) else None

    def module_call(self, e: ast.Call, f: ast.Attribute, path: str) -> Type:
        if path.partition(".")[0] not in self.module.imported:
            raise missing_module(f, path)
        known = self.libraries.functions.get(path)
        if known is not None:
            return known(self, e, self.hints.get(e))
        derived, count = self.libraries.derived, len(e.args) + len(e.keywords)
        found = derived.get(f"{path}/{count}") or derived.get(path)
        if found is None or found.check is None:
            why = self.libraries.refused.get(path)
            message = f"`{path}` is not supported here" + (f": {why.reason}" if why else "")
            raise error_at(f, Code.UNRESOLVED_IMPORT, message, help_only(why.advice) if why and why.advice else None)
        return found.check(self, e, self.hints.get(e))

    def library_call(self, e: ast.Call, name: str) -> Type | None:
        check = self.libraries.functions.get(self.libraries.named(name, self.module.brought))
        return None if check is None else check(self, e, None)

    def library_static(self, e: ast.Call, f: ast.Attribute) -> Type | None:
        if not isinstance(f.value, ast.Name) or self.local(f.value.id):
            return None
        owner = self.libraries.named(f.value.id, self.module.brought)
        given = self.libraries.classes.get(owner)
        if given is None:
            return None
        if f.attr not in given:
            raise error_at(f, Code.UNRESOLVED_ATTRIBUTE, f"typethon has no `{owner}.{f.attr}`")
        return given[f.attr](self, e, None)

    def library_method(self, e: ast.Call, name: str, recv: Type, callee: Func | None) -> Type | None:
        known = f"{recv.name}.{name}" if isinstance(recv, OpaqueT) else callee.name if callee is not None else ""
        others = f"{recv.name}.{ANY_METHOD}" if isinstance(recv, OpaqueT) else ""
        check = self.libraries.methods.get(known) or self.libraries.methods.get(others)
        return None if check is None else check(self, e, self.hints.get(e))

    def prepare_arguments(self, e: ast.Call, callee: Func) -> None:
        prepare = self.libraries.prepare.get(callee.name)
        if prepare is not None:
            prepare(e)
