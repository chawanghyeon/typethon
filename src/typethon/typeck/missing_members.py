import ast
import io

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    Applicability,
    CompileError,
    Fix,
    error_at,
    help_only,
    replaced,
    written_after,
)
from typethon.middle.near_names import near_fix
from typethon.middle.types import (
    BFILE,
    BOOL,
    BYTES,
    FILE,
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
    show,
)
from typethon.syntax.astutil import source_text, stands_for, tree_text
from typethon.syntax.expressions import is_held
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


def called_where_written(e: ast.Attribute) -> Fix:
    again = f", which reads `{source_text(e.value)}` again" if is_held(e.value) else ""
    return help_only(f"write `{source_text(e)}(...)` at each call{again}")


def no_fields(e: ast.Attribute, base: Type, fix: Fix | None) -> CompileError:
    message = f"{show(base)} has no fields"
    if names_method(e, base):
        message = f"`{e.attr}` is a method of {show(base)}, so it is called where it is written"
    return error_at(e, Code.UNRESOLVED_ATTRIBUTE, message, fix)


def names_method(e: ast.Attribute, base: Type) -> bool:
    return isinstance(e.ctx, ast.Load) and callable(getattr(kind_of(base), e.attr, None))


def other_spelling(e: ast.Attribute, base: Type) -> Fix | None:
    method = names_method(e, base)
    if method and base in (STR, BYTES) and (e.attr in WITHOUT_ARGUMENTS or e.attr.startswith("is")):
        written = f"{source_text(e)}()"
        return Fix(f"call the method: `{written}`", Applicability.UNSAFE, (written_after(e, "()"),))
    if method:
        return called_where_written(e)
    if base != JSONV and not (isinstance(base, DictT) and base.key == STR):
        return None
    whole = stands_for(e)
    held = whole.value if isinstance(whole, ast.Attribute) else e.value
    text = tree_text(ast.Subscript(held, ast.Constant(e.attr), ast.Load()))
    if base == JSONV:
        return help_only(f"a JSON object is read by its keys, as `{text}`; a model needs a variable of its own type")
    return Fix(f"it is a key: `{text}`", Applicability.UNSAFE, (replaced(e, text),))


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
PLAIN: dict[Type, type] = {
    STR: str,
    BYTES: bytes,
    INT: int,
    FLOAT: float,
    BOOL: bool,
    JSONV: dict,
    FILE: io.TextIOWrapper,
    BFILE: io.BufferedRandom,
}
WITHOUT_ARGUMENTS = {"lower", "upper", "title", "capitalize", "casefold", "swapcase", "strip", "lstrip", "rstrip"}
