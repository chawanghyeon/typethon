import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.expand.dataclass_funcs import HIDDEN
from typethon.middle.program import Func, Once
from typethon.middle.types import BOOL, FLOAT, INT, NONE, STR, ClassT, DynT, EnumT, Mode, OptT, Type
from typethon.syntax.astutil import access_path, calls_hidden, hidden_name, loaded, part_of, placed
from typethon.syntax.walk import walk
from typethon.typeck.context import CheckContext


def copyable(t: Type) -> bool:
    if isinstance(t, OptT):
        return copyable(t.inner)
    return t in (INT, FLOAT, BOOL, STR, NONE) or isinstance(t, EnumT)


def plain_path(e: ast.expr) -> bool:
    return all(isinstance(n, ast.Name | ast.Attribute | ast.Load) for n in walk(e))


class DataclassCalls(CheckContext):
    def is_dataclass_call(self, e: ast.Call) -> bool:
        return calls_hidden(e, HIDDEN)

    def dataclass_owner(self, first: ast.expr) -> tuple[str | None, bool]:
        if isinstance(first, ast.Name) and first.id in self.classes and first.id not in self.current().vars:
            return first.id, True
        t = self.expr(first, None, Mode.READ)
        return (t.name, False) if isinstance(t, ClassT | DynT) else (None, False)

    def dataclass_call(self, e: ast.Call) -> Type:
        name = hidden_name(e, HIDDEN)
        if not e.args or isinstance(e.args[0], ast.Starred) or (name != "replace" and (len(e.args) > 1 or e.keywords)):
            raise error_at(e, Code.INVALID_ARGUMENTS, f"`{name}` takes one dataclass object")
        owner, as_class = self.dataclass_owner(e.args[0])
        if name == "is_dataclass":
            return self.dataclass_truth(e, owner is not None and self.classes[owner].dataclass)
        if owner is None or not self.classes[owner].dataclass:
            raise error_at(e.args[0], Code.INVALID_ARGUMENT_TYPE, f"`{name}` takes an object of a dataclass")
        if name == "replace":
            return self.dataclass_replace(e, owner, as_class)
        return getattr(self, f"dataclass_{name}")(e, owner, as_class)

    def called_instead(self, e: ast.Call, callee: Func, args: list[ast.expr], what: str) -> Type:
        e.func, e.args = loaded(callee.name, e.func), args
        return self.invoke(e, callee, callee.params, what)

    def dataclass_truth(self, e: ast.Call, value: bool) -> Type:
        callee = self.funcs["dataclass__yes" if value else "dataclass__no"]
        return self.called_instead(e, callee, [], "`is_dataclass`")

    def dataclass_astuple(self, e: ast.Call, owner: str, as_class: bool) -> Type:
        callee = self.funcs.get(f"{owner}__astuple")
        if as_class or callee is None:
            raise error_at(
                e.args[0],
                Code.INVALID_ARGUMENT_TYPE,
                "`astuple` takes an object whose fields are `int`, `float`, `bool`, `str`, enums or optionals of "
                f"them, which `{owner}` does not have",
            )
        return self.called_instead(e, callee, e.args, "`astuple`")

    def dataclass_fields(self, e: ast.Call, owner: str, as_class: bool) -> Type:
        callee = self.funcs.get(f"{owner}__fields")
        if callee is None:
            raise error_at(e, Code.INVALID_ARGUMENT_TYPE, f"`fields` of `{owner}` is not available")
        if not as_class and not plain_path(e.args[0]):
            raise error_at(e.args[0], Code.INVALID_ARGUMENT_TYPE, "`fields` takes a variable or a class name")
        return self.called_instead(e, callee, [], "`fields`")

    def dataclass_replace(self, e: ast.Call, owner: str, as_class: bool) -> Type:
        first = e.args[0]
        given = {kw.arg: kw for kw in e.keywords if kw.arg is not None}
        if as_class or len(e.args) > 1 or len(given) != len(e.keywords) or not plain_path(first):
            raise error_at(
                e,
                Code.INVALID_ARGUMENTS,
                "`replace` takes a variable or a field of one, then the new values as keywords",
            )
        cls = self.classes[owner]
        unknown = next((k for k in given if k not in cls.fields), None)
        if unknown is not None:
            raise error_at(given[unknown], Code.INVALID_ARGUMENTS, f"`{owner}` has no field `{unknown}`")
        for name, ft in cls.fields.items():
            if name not in given and not copyable(ft):
                raise error_at(
                    first,
                    Code.INVALID_ARGUMENT_TYPE,
                    f"`replace` would share the field `{name}` with the old object in CPython, which typethon cannot",
                    help_only(f"pass `{name}=` with a new value, as `{name}=list({name})` copies a list"),
                )
        keywords = [placed(ast.keyword(name, kw.value), e) for name, kw in given.items()]
        reads = {name: self.read_again(first) for name in cls.fields if name not in given}
        keywords += [placed(ast.keyword(name, part_of(read, name, first)), e) for name, read in reads.items()]
        if any(part in self.rewrites for part in access_path(first)):
            self.once[e] = Once([(first, *reads.values())])
        e.func, e.args, e.keywords = loaded(owner, e.func), [], keywords
        return self.call_named(e, owner)
