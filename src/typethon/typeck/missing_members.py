import ast

from typethon.diagnostics.errors import Fix, help_only
from typethon.typeck.lineage import extending, made_by_library
from typethon.typeck.state import FnCtxt


def set_below(cx: FnCtxt, owner: str, name: str) -> Fix | None:
    for cls in extending(cx, owner):
        who = f"`{cls}`, which extends `{owner}`,"
        if f"{cls}.{name}" in cx.funcs:
            how = f"declare it in `{owner}` too, as an `@abstractmethod` of a class that extends `ABC`"
            return help_only(f"{who} defines `{name}`; {how}")
        if name in cx.classes[cls].fields:
            return help_only(f"{who} sets `{name}`; assign `self.{name}` in the `__init__` of `{owner}` too")
    return None


def missing_field(cx: FnCtxt, e: ast.Attribute, owner: str) -> Fix | None:
    if isinstance(e.ctx, ast.Load) and f"{owner}.{e.attr}" in cx.funcs:
        return help_only(f"`{e.attr}` is a method; call it, or annotate where it goes, as `f: Callable[[], int]`")
    found = set_below(cx, owner, e.attr)
    if found is not None or isinstance(e.ctx, ast.Load):
        return found
    if cx.classes[owner].dataclass or made_by_library(cx, owner):
        return None
    return help_only(f"give `{owner}` an `__init__` that assigns `self.{e.attr}` first")
