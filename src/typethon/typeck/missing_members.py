import ast

from typethon.diagnostics.errors import Fix, help_only
from typethon.middle.types import LOST, ClassT, DynT, Type
from typethon.typeck.lineage import extending, of_library_class, unresolved
from typethon.typeck.mixins import below, declared_abstract, hidden_by
from typethon.typeck.state import FnCtxt


def set_below(cx: FnCtxt, owner: str, name: str) -> Fix | None:
    hidden = hidden_by(cx, owner, name)
    if hidden is not None:
        cls, own = hidden
        return help_only(
            f"list `{own}`, which defines `{name}`, before `{owner}` in the bases of `{cls}`, "
            f"and declare `{name}` in `{owner}` as an `@abstractmethod`"
        )
    for cls in dict.fromkeys([*extending(cx, owner), *below(cx, owner)]):
        who = f"`{cls}`, which extends `{owner}`,"
        if f"{cls}.{name}" in cx.funcs:
            how = f"declare it in `{owner}` too, as an `@abstractmethod` of a class that extends `ABC`"
            return help_only(f"{who} defines `{name}`; {how}")
        if name in cx.classes[cls].fields:
            return help_only(f"{who} sets `{name}`; assign `self.{name}` in the `__init__` of `{owner}` too")
    return None


def missing_method(cx: FnCtxt, t: Type, name: str) -> Fix | None:
    if not isinstance(t, ClassT | DynT):
        return None
    return declared_abstract(cx, t.name, name, False) or set_below(cx, t.name, name)


def field_lost(cx: FnCtxt, t: Type, name: str) -> bool:
    owner = cx.classes.get(t.name) if isinstance(t, ClassT | DynT) else None
    if owner is None or name not in cx.constructed.get(owner.name, ()) or owner.fields.get(name, LOST) != LOST:
        return False
    return bool(cx.errors.found) or unresolved(cx.funcs[f"{owner.name}.__init__"])


def missing_field(cx: FnCtxt, e: ast.Attribute, owner: str) -> Fix | None:
    if isinstance(e.ctx, ast.Load) and f"{owner}.{e.attr}" in cx.funcs:
        return help_only(f"`{e.attr}` is a method; call it, or annotate where it goes, as `f: Callable[[], int]`")
    made = declared_abstract(cx, owner, e.attr, True) if isinstance(e.ctx, ast.Load) else None
    found = made or set_below(cx, owner, e.attr)
    if found is not None or isinstance(e.ctx, ast.Load):
        return found
    if cx.classes[owner].dataclass or of_library_class(cx, owner):
        return None
    return help_only(f"give `{owner}` an `__init__` that assigns `self.{e.attr}` first")
