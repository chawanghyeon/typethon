import ast
import string

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.middle.types import STR, ListT, Mode, TupleT, Type, immutable, of_any_length, show
from typethon.syntax.astutil import source_text
from typethon.syntax.calls import calls_builtin, starred
from typethon.syntax.expressions import bool_literal
from typethon.syntax.new_nodes import called
from typethon.typeck.arguments import rewritten_call
from typethon.typeck.iteration import listed_argument
from typethon.typeck.state import FnCtxt
from typethon.typeck.templates import Uses, define

COLUMNS = string.Template("""def ttw__columns(ttw__rows) -> list[tuple[$item, ...]]:
    width = min((len(row) for row in ttw__rows), default=0)
    return [tuple([row[i] for row in ttw__rows]) for i in range(width)]
""")
LETTERS = """def ttw__columns(ttw__rows) -> list[tuple[str, ...]]:
    letters = [[letter for letter in row] for row in ttw__rows]
    width = min((len(row) for row in letters), default=0)
    return [tuple([row[i] for row in letters]) for i in range(width)]
"""
FIXED = string.Template("""def ttw__columns(ttw__rows) -> list[tuple[$item, ...]]:
    return [$parts] if ttw__rows else []
""")
PARTED = string.Template("""def ttw__columns(ttw__rows) -> tuple[$items]:
    if not ttw__rows:
        raise ValueError("not enough values to unpack (expected $count, got 0)")
    return ($parts,)
""")


def turns_rows(e: ast.expr) -> bool:
    return isinstance(e, ast.Call) and calls_builtin(e, "zip") and starred(e.args)


def is_strict(e: ast.Call) -> bool | None:
    given = [bool_literal(kw.value) if kw.arg == "strict" else None for kw in e.keywords]
    return given[0] if given else False


def item_of(row: Type) -> Type:
    return row.elem if isinstance(row, ListT) else STR


def rows_given(cx: FnCtxt, e: ast.Call) -> tuple[ast.expr, Type]:
    first, strict = e.args[0], is_strict(e)
    if len(e.args) != 1 or strict is None or not isinstance(first, ast.Starred):
        raise error_at(
            e,
            Code.INVALID_CALL,
            "`zip` takes each list by name, or all of them as the rows of one list, `zip(*rows)`",
        )
    rows = listed_argument(cx, first.value, "zip")
    t = cx.enter.expr(cx, rows, None, Mode.READ)
    if not isinstance(t, ListT) or not (isinstance(t.elem, TupleT) or t.elem == STR or of_any_length(t.elem)):
        raise error_at(
            first,
            Code.INVALID_ARGUMENT_TYPE,
            f"`zip(*rows)` turns the rows of a list of lists, tuples or texts into columns, got {show(t)}",
        )
    if strict and not isinstance(t.elem, TupleT):
        raise error_at(
            e,
            Code.UNSUPPORTED_SYNTAX,
            "`zip(*rows, strict=True)` takes rows that are tuples of one length",
            help_only("compare the lengths of the lists first, and leave out `strict=True`"),
        )
    held = t.elem.elems if isinstance(t.elem, TupleT) else (item_of(t.elem),)
    shared = next((item for item in held if not immutable(item)), None)
    if shared is not None:
        raise error_at(
            first,
            Code.SHARED_REFERENCE,
            f"each {show(shared)} of `{source_text(first.value)}` would be in a row and in a column in CPython",
            help_only("loop over the positions, `for i in range(len(rows[0])):`, and read `row[i]` of each row"),
        )
    return rows, t


def column_parts(t: TupleT) -> str:
    return ", ".join(f"tuple([row[{i}] for row in ttw__rows])" for i in range(len(t.elems)))


def columns(cx: FnCtxt, e: ast.Call) -> Type:
    rows, t = rows_given(cx, e)
    assert isinstance(t, ListT)
    if isinstance(t.elem, TupleT) and len(set(t.elem.elems)) != 1:
        raise error_at(
            e,
            Code.MISMATCHED_TYPES,
            f"the columns of `{source_text(e)}` have different types, as a row is {show(t.elem)}",
            help_only("give each column a name: `a, b = zip(*rows)`"),
        )
    if isinstance(t.elem, TupleT):
        source = FIXED.substitute(item=show(t.elem.elems[0]), parts=column_parts(t.elem))
    else:
        source = LETTERS if t.elem == STR else COLUMNS.substitute(item=show(item_of(t.elem)))
    name = define(Uses(cx, e), f"$columns({show(t)})", source, [t])
    return rewritten_call(cx, e, called(name, [rows], e))


def named_columns(cx: FnCtxt, e: ast.expr, count: int) -> ast.expr:
    if not isinstance(e, ast.Call) or not turns_rows(e):
        return e
    rows, t = rows_given(cx, e)
    row = t.elem if isinstance(t, ListT) else None
    if not isinstance(row, TupleT) or len(row.elems) != count:
        return e
    items = ", ".join(f"tuple[{show(item)}, ...]" for item in row.elems)
    source = PARTED.substitute(items=items, count=count, parts=column_parts(row))
    name = define(Uses(cx, e), f"$parted({show(t)})", source, [t])
    return called(name, [rows], e)
