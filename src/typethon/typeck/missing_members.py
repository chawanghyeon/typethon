import ast
import re

from typethon.diagnostics.errors import (
    Applicability,
    Fix,
    help_only,
    replaced,
    source_lines,
    span_of,
    written_after,
)
from typethon.middle.near_names import near_fix
from typethon.middle.types import (
    BOOL,
    BYTES,
    FLOAT,
    INT,
    JSONV,
    LOST,
    STR,
    ClassT,
    DictT,
    DynT,
    FrozenSetT,
    ListT,
    SetT,
    TupleT,
    Type,
    VarTupleT,
)
from typethon.syntax.astutil import source_text, stands_for, tree_text
from typethon.typeck.lineage import extending, of_library_class, unresolved
from typethon.typeck.mixins import below, declared_abstract, hidden_by
from typethon.typeck.state import FnCtxt


def left_out(cx: FnCtxt, owner: str, name: str) -> Fix | None:
    held = cx.classes.get(owner)
    base = None if held is None else held.base
    while base is not None and name not in (*cx.classes[base].fields, *cx.constructed.get(base, ())):
        base = cx.classes[base].base
    if base is None or f"{owner}.__init__" not in cx.funcs:
        return None
    return help_only(f"`{base}` sets `{name}`; call `super().__init__(...)` first in the `__init__` of `{owner}`")


def set_below(cx: FnCtxt, owner: str, name: str) -> Fix | None:
    hidden = hidden_by(cx, owner, name)
    if hidden is not None:
        cls, own = hidden
        return help_only(
            f"list `{own}`, which defines `{name}`, before `{owner}` in the bases of `{cls}`, "
            f"and declare `{name}` in `{owner}` as an `@abstractmethod`"
        )
    unset = left_out(cx, owner, name)
    if unset is not None:
        return unset
    for cls in dict.fromkeys([*extending(cx, owner), *below(cx, owner)]):
        who = f"`{cls}`, which extends `{owner}`,"
        if f"{cls}.{name}" in cx.funcs:
            how = f"declare it in `{owner}` too, as an `@abstractmethod` of a class that extends `ABC`"
            return help_only(f"{who} defines `{name}`; {how}")
        if name in cx.classes[cls].fields:
            return help_only(f"{who} sets `{name}`; assign `self.{name}` in the `__init__` of `{owner}` too")
    return None


def missing_method(cx: FnCtxt, t: Type, f: ast.Attribute) -> Fix | None:
    if not isinstance(t, ClassT | DynT) or t == JSONV:
        return None
    return declared_abstract(cx, t.name, f.attr, False) or set_below(cx, t.name, f.attr) or near_member(cx, f, t.name)


def near_member(cx: FnCtxt, e: ast.Attribute, owner: str) -> Fix | None:
    own, held = f"{owner}.", cx.classes.get(owner)
    methods = [name.removeprefix(own) for name in cx.funcs if name.startswith(own)]
    return near_fix(cx.errors, e, e.attr, [*methods, *(() if held is None else held.fields)])


def field_lost(cx: FnCtxt, t: Type, name: str) -> bool:
    owner = cx.classes.get(t.name) if isinstance(t, ClassT | DynT) else None
    if owner is None or name not in cx.constructed.get(owner.name, ()) or owner.fields.get(name, LOST) != LOST:
        return False
    return bool(cx.errors.found) or unresolved(cx.funcs[f"{owner.name}.__init__"])


def uncalled(e: ast.Attribute) -> Fix:
    if isinstance(e.value, ast.Name):
        return help_only(f"`{e.attr}` is a method; call it, or annotate where it goes, as `f: Callable[[], int]`")
    return help_only(f"`{e.attr}` is a method; call it, or keep `{source_text(e.value)}` in a variable first")


def missing_field(cx: FnCtxt, e: ast.Attribute, owner: str) -> Fix | None:
    if isinstance(e.ctx, ast.Load) and f"{owner}.{e.attr}" in cx.funcs:
        return uncalled(e)
    made = declared_abstract(cx, owner, e.attr, True) if isinstance(e.ctx, ast.Load) else None
    found = made or set_below(cx, owner, e.attr)
    if found is None and isinstance(e.ctx, ast.Load) and owner != JSONV.name:
        return near_member(cx, e, owner)
    if found is not None or isinstance(e.ctx, ast.Load):
        return found
    if cx.classes[owner].dataclass or of_library_class(cx, owner):
        return None
    return help_only(f"give `{owner}` an `__init__` that assigns `self.{e.attr}` first")


def other_spelling(e: ast.Attribute, base: Type, source: str) -> Fix | None:
    method = isinstance(e.ctx, ast.Load) and callable(getattr(kind_of(base), e.attr, None))
    if method and base in (STR, BYTES) and (e.attr in WITHOUT_ARGUMENTS or e.attr.startswith("is")):
        written = f"{source_text(e)}()"
        return Fix(f"call the method: `{written}`", Applicability.UNSAFE, (written_after(e, "()"),))
    if method:
        return help_only(f"`{e.attr}` is a method: call it, as `{source_text(e)}(...)`")
    if base != JSONV and not (isinstance(base, DictT) and base.key == STR):
        return None
    whole = stands_for(e)
    held = whole.value if isinstance(whole, ast.Attribute) else e.value
    text = tree_text(ast.Subscript(held, ast.Constant(e.attr), ast.Load()))
    if base == JSONV:
        return help_only(f"a JSON object is read by its keys, as `{text}`; a model needs a variable of its own type")
    message, line = f"it is a key: `{text}`", source_lines(source)[span_of(e).line - 1 : span_of(e).line]
    if any(map(SINGLE_QUOTED.search, line)):
        return help_only(message)
    return Fix(message, Applicability.UNSAFE, (replaced(e, text),))


def kind_of(t: Type) -> type | None:
    return next((kind for held, kind in HELD if isinstance(t, held)), PLAIN.get(t))


HELD: tuple[tuple[type, type], ...] = (
    (VarTupleT, tuple),
    (ListT, list),
    (DictT, dict),
    (FrozenSetT, frozenset),
    (SetT, set),
    (TupleT, tuple),
)
PLAIN: dict[Type, type] = {STR: str, BYTES: bytes, INT: int, FLOAT: float, BOOL: bool, JSONV: dict}
WITHOUT_ARGUMENTS = {"lower", "upper", "title", "capitalize", "casefold", "swapcase", "strip", "lstrip", "rstrip"}
SINGLE_QUOTED = re.compile(r"\b(?:f|rf|fr)'(?!'')", re.IGNORECASE)
