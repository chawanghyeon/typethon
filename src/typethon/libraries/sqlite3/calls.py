import ast
from collections.abc import Callable

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, error_at, help_only
from typethon.middle.library import CallCheck, Site
from typethon.middle.natives import PREFIX
from typethon.middle.types import (
    BOOL,
    BYTES,
    FLOAT,
    INT,
    JSONV,
    STR,
    DictT,
    ListT,
    Mode,
    NamedT,
    OptT,
    TupleT,
    Type,
    UnionT,
    VarTupleT,
    parts_of,
    present,
    sequenced,
    show,
)
from typethon.syntax.astutil import placed
from typethon.syntax.calls import called_name
from typethon.syntax.expressions import is_none
from typethon.syntax.new_nodes import called

PACK, PACKS = "sqlite_pack", "sqlite_packs"
ONE, ALL, MANY = "sqlite_one", "sqlite_all", "sqlite_many"
PREPARED = {
    "SqliteConnection.execute": PACK,
    "SqliteConnection.$later": PACK,
    "SqliteCursor.execute": PACK,
    "SqliteRowCursor.execute": PACK,
    "SqliteConnection.executemany": PACKS,
    "SqliteCursor.executemany": PACKS,
    "SqliteRowCursor.executemany": PACKS,
}
CELLS = "int, float, bool, str, bytes or None"
TYPED_ROW = help_only("a tuple with `None` takes its type from a variable, as `row: tuple[str, int | None] = ...`")
PARAMETER_NAMES = ("parameters", "seq_of_parameters")
EXAMPLES = {
    ONE: "row: tuple[int, str] | None = cur.fetchone()",
    ALL: "rows: list[tuple[int, str]] = cur.fetchall()",
    MANY: "rows: list[tuple[int, str]] = cur.fetchmany(10)",
}
BOUND = (INT, FLOAT, BOOL, STR, BYTES, JSONV)
COLUMNS = (INT, FLOAT, STR, BYTES, JSONV)


def bindable(t: Type) -> bool:
    if isinstance(t, OptT):
        return bindable(t.inner)
    if isinstance(t, UnionT):
        return all(m in BOUND for m in t.members)
    return t in BOUND


def parameter_row(t: Type) -> bool:
    if sequenced(t):
        return all(map(bindable, parts_of(t)))
    if isinstance(t, ListT):
        return bindable(t.elem)
    return isinstance(t, DictT) and t.key == STR and bindable(t.value)


def parameter_rows(t: Type, many: bool) -> bool:
    return parameter_row(t.elem) if many and isinstance(t, ListT) else not many and parameter_row(t)


def column(t: Type) -> bool:
    return t in COLUMNS or (isinstance(t, OptT) and t.inner in COLUMNS)


def row_type(t: Type) -> bool:
    if isinstance(t, VarTupleT):
        return column(t.elem)
    return isinstance(t, TupleT) and not isinstance(t, NamedT) and bool(t.elems) and all(map(column, t.elems))


def shaped(name: str, wanted: Type | None) -> bool:
    if name == ONE:
        return isinstance(wanted, OptT) and row_type(wanted.inner)
    return isinstance(wanted, ListT) and not isinstance(wanted, VarTupleT) and row_type(wanted.elem)


LOOSE: dict[str, Type] = {ONE: JSONV, ALL: ListT(JSONV), MANY: ListT(JSONV)}


def read_as(name: str, wanted: Type | None) -> Type | None:
    loose = LOOSE[name]
    if wanted in (None, loose) or present(wanted) == JSONV:
        return loose
    return wanted if shaped(name, wanted) else None


def with_null(site: Site, given: list[ast.expr]) -> Type | None:
    parts = given[0].elts if len(given) == 1 and isinstance(given[0], ast.Tuple) else []
    if not any(map(is_none, parts)) or any(isinstance(part, ast.Starred) for part in parts):
        return None
    return TupleT(tuple(OptT(STR) if is_none(part) else site.base_type(part) for part in parts))


def packing(name: str) -> CallCheck:
    many = name == PACKS
    shown = "a list of rows" if many else "one row"

    def check(site: Site, e: ast.Call, expected: Type | None) -> Type:
        (t,) = site.args(e, [(with_null(site, e.args), Mode.READ)], "SQL parameters")
        if not parameter_rows(t, many):
            message = f"SQL parameters are {shown}, each a tuple, list or dict[str, ...] of {CELLS}, got {show(t)}"
            raise error_at(e.args[0], Code.INVALID_ARGUMENT_TYPE, message, TYPED_ROW)
        site.derive(e, name)
        return BYTES

    return check


def prepared(name: str) -> Callable[[ast.Call], None]:
    wrapper = PREFIX + name

    def wrapped(arg: ast.expr) -> ast.expr:
        return arg if called_name(arg) == wrapper else called(wrapper, [arg], arg)

    def prepare(e: ast.Call) -> None:
        if len(e.args) > 1:
            e.args[1] = wrapped(e.args[1])
        for keyword in e.keywords:
            if keyword.arg in PARAMETER_NAMES:
                keyword.value = wrapped(keyword.value)

    return prepare


def fetching(method: str, name: str) -> CallCheck:
    def check(site: Site, e: ast.Call, expected: Type | None) -> Type:
        found = read_as(name, expected)
        if expected is not None and found is None:
            raise rows_error(e, method, name, expected)
        if name == MANY:
            site.arguments[e] = [fetch_size(e)]
            site.args(e, [(INT, Mode.READ)], "`fetchmany`")
        else:
            site.arity(e, e.args, 0, f"`{method}`")
        site.lend_receiver(e)
        site.derive(e, name)
        assert found is not None
        return found

    return check


def fetch_size(e: ast.Call) -> ast.expr:
    if e.args:
        return e.args[0]
    named = [k.value for k in e.keywords if k.arg == "size"]
    return named[0] if named else placed(ast.Constant(1), e)


def rows_error(e: ast.Call, method: str, name: str, wanted: Type) -> CompileError:
    if name == ONE and row_type(wanted):
        message = f"`{method}` gives None when no row is left, which {show(wanted)} does not hold"
        help_text = f"write `row: {show(OptT(wanted))} = ...`, then `assert row is not None` before you read it"
        return error_at(e, Code.OPTIONAL_VALUE, message, help_only(help_text))
    example = help_only(f"say what a row is where you read it, as `{EXAMPLES[name]}`")
    message = f"`{method}` cannot read rows as {show(wanted)}: a row is a tuple of int, float, str or bytes columns"
    return error_at(e, Code.INVALID_ASSIGNMENT, message, example)


FETCHES = {"fetchone": ONE, "fetchall": ALL, "fetchmany": MANY}
ROWS = {f"SqliteCursor.{method}": fetching(method, name) for method, name in FETCHES.items()}
UNPLACED = {f"SqliteCursor.{method}": LOOSE[name] for method, name in FETCHES.items()}
