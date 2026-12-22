import ast

from typethon.astutil import called, calls_hidden, hidden_name, loaded, write_as
from typethon.codes import Code
from typethon.context import CheckContext
from typethon.errors import error_at, help_only
from typethon.fs import FS_CALLS, HIDDEN, PATH_HIDDEN, PATH_PROPERTIES, QUALIFIER, c_name, is_path_name
from typethon.program import Extern, Func, Rewrite
from typethon.types import NONE, STR, Mode, NewT, Type, components

SHOWN_PATH = "CPython shows a `Path` as `PosixPath('...')`, which typethon does not print"
OPEN_PATH = "`open` of a Path is written `with p.open(...) as f:` or `f = p.open(...)`, where a file is made"


class FsCalls(CheckContext):
    def is_fs_call(self, e: ast.Call) -> bool:
        return calls_hidden(e, HIDDEN)

    def fs_call(self, e: ast.Call) -> Type:
        name = hidden_name(e, HIDDEN)
        if name not in FS_CALLS:
            raise error_at(e.func, Code.UNRESOLVED_REFERENCE, f"`{HIDDEN}{name}` is not defined")
        params, ret = FS_CALLS[name]
        self.read_args(e, name, (params, NONE))
        self.calls[e] = Extern(c_name(name))
        return self.path_type() if isinstance(ret, str) else ret

    def path_type(self) -> NewT:
        label = next(name for name in self.new_types if is_path_name(name))
        return NewT("str", label)

    def is_path(self, t: Type) -> bool:
        return isinstance(t, NewT) and is_path_name(t.label)

    def path_function(self, t: Type, name: str) -> Func | None:
        assert isinstance(t, NewT)
        return self.funcs.get(f"{t.label}{QUALIFIER}{name}")

    def path_call(self, e: ast.expr, callee: Func, args: list[ast.expr]) -> Type:
        call = called(callee.name, args, e)
        write_as(call, e)
        t = self.expr(call, None, Mode.OWN)
        self.rewrites[e] = Rewrite(call)
        return t

    def path_attribute(self, e: ast.Attribute, base: Type) -> Type | None:
        if not self.is_path(base) or not isinstance(e.ctx, ast.Load):
            return None
        callee = self.path_function(base, e.attr) if e.attr in PATH_PROPERTIES else None
        if callee is None:
            raise error_at(e, Code.UNRESOLVED_ATTRIBUTE, f"typethon's `Path` has no attribute `{e.attr}`")
        return self.path_call(e, callee, [e.value])

    def path_method(self, e: ast.Call, f: ast.Attribute, recv: Type) -> Type:
        name = f.attr
        if name in PATH_PROPERTIES:
            raise error_at(e, Code.INVALID_CALL, f"`{name}` is a property of a `Path`, read without `()`")
        callee = None if name in PATH_HIDDEN else self.path_function(recv, name)
        if callee is None:
            message = OPEN_PATH if name == "open" else f"typethon's `Path` has no method `{name}`"
            raise error_at(f, Code.UNRESOLVED_ATTRIBUTE, message)
        e.func = loaded(callee.name, f)
        e.args = [f.value, *e.args]
        shown = f"`{name}`"
        return self.invoke(e, callee, callee.params, shown)

    def path_join(self, e: ast.BinOp, left: Type) -> Type:
        callee = self.path_function(left, "divide")
        assert callee is not None
        return self.path_call(e, callee, [e.left, e.right])

    def path_new(self, e: ast.Call, name: str) -> Type:
        callee = self.funcs[f"{name}{QUALIFIER}make"]
        e.func = loaded(callee.name, e.func)
        return self.call_named(e, callee.name)

    def path_comparison(self, left: Type, right: Type, e: ast.Compare) -> None:
        if self.is_path(left) != self.is_path(right) and left == STR == right:
            raise error_at(
                e,
                Code.UNSUPPORTED_OPERATOR,
                "a `Path` is never equal to a `str` in CPython",
                help_only("compare `str(path)` with the text, or `Path(text)` with the path"),
            )

    def shows_path(self, t: Type, by_repr: bool) -> bool:
        if self.is_path(t):
            return by_repr
        return any(self.shows_path(c, True) for c in components(t))

    def reject_path_repr(self, t: Type, node: ast.expr, code: Code, kind: str) -> None:
        if self.shows_path(t, kind == "repr"):
            raise error_at(node, code, SHOWN_PATH, help_only("show `str(path)`"))
