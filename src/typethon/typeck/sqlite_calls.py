import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.middle.program import CallTarget, Func, Intrinsic
from typethon.middle.types import (
    BOOL,
    BYTES,
    FLOAT,
    INT,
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
    show,
)
from typethon.stdlib.sql.sqlite_prelude import HIDDEN
from typethon.syntax.astutil import called, called_name, calls_hidden, hidden_name, placed
from typethon.typeck.context import CheckContext

PACKS = {"pack": Intrinsic.SQLITE_PACK, "packs": Intrinsic.SQLITE_PACKS}
WRAPPED = {
    "SqliteConnection.execute": "pack",
    "SqliteCursor.execute": "pack",
    "SqliteConnection.executemany": "packs",
    "SqliteCursor.executemany": "packs",
}
PARAMETER_NAMES = ("parameters", "seq_of_parameters")
ROWS = {
    "SqliteCursor.fetchone": Intrinsic.SQLITE_ONE,
    "SqliteCursor.fetchall": Intrinsic.SQLITE_ALL,
    "SqliteCursor.fetchmany": Intrinsic.SQLITE_MANY,
}
EXAMPLES = {
    Intrinsic.SQLITE_ONE: "row: tuple[int, str] | None = cur.fetchone()",
    Intrinsic.SQLITE_ALL: "rows: list[tuple[int, str]] = cur.fetchall()",
    Intrinsic.SQLITE_MANY: "rows: list[tuple[int, str]] = cur.fetchmany(10)",
}
BOUND = (INT, FLOAT, BOOL, STR, BYTES)
COLUMNS = (INT, FLOAT, STR, BYTES)


def bindable(t: Type) -> bool:
    if isinstance(t, OptT):
        return bindable(t.inner)
    if isinstance(t, UnionT):
        return all(m in BOUND for m in t.members)
    return t in BOUND


def parameter_row(t: Type) -> bool:
    if isinstance(t, TupleT):
        return all(map(bindable, t.elems))
    if isinstance(t, ListT):
        return bindable(t.elem)
    return isinstance(t, DictT) and t.key == STR and bindable(t.value)


def parameter_rows(t: Type, many: bool) -> bool:
    return parameter_row(t.elem) if many and isinstance(t, ListT) else not many and parameter_row(t)


def column(t: Type) -> bool:
    return t in COLUMNS or (isinstance(t, OptT) and t.inner in COLUMNS)


def row_type(t: Type) -> bool:
    return isinstance(t, TupleT) and not isinstance(t, NamedT) and bool(t.elems) and all(map(column, t.elems))


def shaped(intrinsic: Intrinsic, wanted: Type | None) -> bool:
    if intrinsic is Intrinsic.SQLITE_ONE:
        return isinstance(wanted, OptT) and row_type(wanted.inner)
    return isinstance(wanted, ListT) and not isinstance(wanted, VarTupleT) and row_type(wanted.elem)


class SqliteCalls(CheckContext):
    calls: dict[ast.Call, CallTarget]
    row_hints: dict[ast.Call, Type | None]

    def is_sqlite_call(self, e: ast.Call) -> bool:
        return calls_hidden(e, HIDDEN) and hidden_name(e, HIDDEN) in PACKS

    def sqlite_pack(self, e: ast.Call) -> Type:
        name = hidden_name(e, HIDDEN)
        (t,) = self.args(e, [(None, Mode.READ)], "SQL parameters")
        if not parameter_rows(t, name == "packs"):
            shown = "a list of rows" if name == "packs" else "one row"
            raise error_at(
                e.args[0],
                Code.INVALID_ARGUMENT_TYPE,
                f"SQL parameters are {shown}, each a tuple, list or dict[str, ...] of int, float, bool, str, bytes "
                f"or None, got {show(t)}",
                help_only("a tuple with `None` takes its type from a variable, as `row: tuple[str, int | None] = ...`"),
            )
        self.calls[e] = PACKS[name]
        return BYTES

    def sqlite_hint(self, e: ast.Call, expected: Type | None) -> None:
        if isinstance(e.func, ast.Attribute) and e.func.attr in ("fetchone", "fetchall", "fetchmany"):
            self.row_hints[e] = expected

    def sqlite_params(self, e: ast.Call, callee: Func) -> None:
        kind = WRAPPED.get(callee.name)
        if kind is None:
            return
        wrapper = HIDDEN + kind
        if len(e.args) > 1:
            e.args[1] = self.wrapped(e.args[1], wrapper)
        for keyword in e.keywords:
            if keyword.arg in PARAMETER_NAMES:
                keyword.value = self.wrapped(keyword.value, wrapper)

    def wrapped(self, arg: ast.expr, wrapper: str) -> ast.expr:
        return arg if called_name(arg) == wrapper else called(wrapper, [arg], arg)

    def sqlite_rows(self, e: ast.Call, f: ast.Attribute, callee: Func, recv: Type) -> Type | None:
        intrinsic = ROWS.get(callee.name)
        if intrinsic is None:
            return None
        wanted = self.row_hints.get(e)
        if not shaped(intrinsic, wanted):
            raise self.rows_error(e, f.attr, intrinsic, wanted)
        assert wanted is not None
        if intrinsic is Intrinsic.SQLITE_MANY:
            self.arguments[e] = [self.fetch_size(e)]
            self.args(e, [(INT, Mode.READ)], "`fetchmany`")
        else:
            self.arity(e, e.args, 0, f"`{f.attr}`")
        self.receive(f.value, recv, Mode.READ)
        self.calls[e] = intrinsic
        return wanted

    def fetch_size(self, e: ast.Call) -> ast.expr:
        if e.args:
            return e.args[0]
        named = [k.value for k in e.keywords if k.arg == "size"]
        return named[0] if named else placed(ast.Constant(1), e)

    def rows_error(self, e: ast.Call, name: str, intrinsic: Intrinsic, wanted: Type | None) -> Exception:
        example = help_only(f"say what a row is where you read it, as `{EXAMPLES[intrinsic]}`")
        if wanted is None:
            message = f"`{name}` does not know the type of a row: the columns of a query have no type until you name it"
            return error_at(e, Code.MISSING_ANNOTATION, message, example)
        message = f"`{name}` cannot read rows as {show(wanted)}: a row is a tuple of int, float, str or bytes columns"
        return error_at(e, Code.INVALID_ASSIGNMENT, message, example)
