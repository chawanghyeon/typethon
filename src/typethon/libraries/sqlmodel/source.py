import ast

from typethon.libraries.sqlmodel.tables import Column, Table, function_name, index_ddl, ordered, table_ddl
from typethon.middle.natives import built, indented

IMPORTS = "import json\nfrom collections.abc import Iterable\nfrom typing import Self\nfrom typethon import inout\n"
PRELUDE = """


class SqlError(Exception):
    pass


class InvalidRequestError(SqlError):
    pass


class NoResultFound(InvalidRequestError):
    pass


class MultipleResultsFound(InvalidRequestError):
    pass


class ArgumentError(SqlError):
    pass


def ttw__sql_ints(items: Iterable[int]) -> str:
    return json.dumps([item for item in items])


def ttw__sql_texts(items: Iterable[str]) -> str:
    return json.dumps([item for item in items])


class SqlEngine:
    def __init__(self, url: str) -> None:
        if not url.startswith("sqlite:///") or url == "sqlite:///" or url == "sqlite:///:memory:":
            raise ArgumentError("only sqlite:///FILE urls are supported")
        self.ttw__path: str = url[10:]


class Session:
    def __init__(self, engine: SqlEngine) -> None:
        self.ttw__conn: SqliteConnection = sqlite3.connect(engine.ttw__path)

    def commit(self) -> None:
        self.ttw__conn.commit()

    def rollback(self) -> None:
        self.ttw__conn.rollback()

    def flush(self) -> None:
        self.ttw__conn.ttw__settle()

    def close(self: inout[Self]) -> None:
        self.ttw__conn.close()


class SqlQuery:
    def __init__(self, head: str) -> None:
        self.ttw__head: str = head
        self.ttw__tests: list[str] = []
        self.ttw__order: list[str] = []
        self.ttw__values: list[int | float | str | bytes | None] = []
        self.ttw__most: int | None = None
        self.ttw__first: int | None = None

    def ttw__copied(self) -> "SqlQuery":
        made = SqlQuery(self.ttw__head)
        made.ttw__tests = self.ttw__tests.copy()
        made.ttw__order = self.ttw__order.copy()
        made.ttw__values = self.ttw__values.copy()
        made.ttw__most = self.ttw__most
        made.ttw__first = self.ttw__first
        return made

    def ttw__where(self, test: str, values: list[int | float | str | bytes | None]) -> "SqlQuery":
        made = self.ttw__copied()
        made.ttw__tests.append(test)
        made.ttw__values += values
        return made

    def ttw__ordered(self, columns: str) -> "SqlQuery":
        made = self.ttw__copied()
        made.ttw__order.append(columns)
        return made

    def ttw__limit(self, most: int | None) -> "SqlQuery":
        made = self.ttw__copied()
        made.ttw__most = most
        return made

    def ttw__offset(self, first: int | None) -> "SqlQuery":
        made = self.ttw__copied()
        made.ttw__first = first
        return made

    def ttw__run(self, conn: SqliteConnection) -> SqliteCursor:
        sql = self.ttw__head
        if self.ttw__tests:
            sql += " WHERE " + " AND ".join(self.ttw__tests)
        if self.ttw__order:
            sql += " ORDER BY " + ", ".join(self.ttw__order)
        values = self.ttw__values.copy()
        if self.ttw__most is not None or self.ttw__first is not None:
            sql += " LIMIT ifnull(?, -1) OFFSET ifnull(?, 0)"
            values.append(self.ttw__most)
            values.append(self.ttw__first)
        return conn.execute(sql, values)
"""
SESSION = "session: Session"
STORED = "ttw__sql_stored"
NOT_FOUND = "No row was found when one was required"
SEVERAL = {
    "one": "Multiple rows were found when exactly one was required",
    "one_or_none": "Multiple rows were found when one or none was required",
}
PICKS = ("first", "one", "one_or_none")


def value_of(c: Column, owner: str) -> str:
    return f"int({owner}.{c.name})" if c.kind == "bool" else f"{owner}.{c.name}"


def values_of(columns: list[Column], owner: str) -> str:
    return "(" + ", ".join(value_of(c, owner) for c in columns) + ",)"


def row_hint(t: Table) -> str:
    return "list[tuple[" + ", ".join(c.read_type for c in t.columns) + "]]"


def selected(t: Table) -> str:
    return ", ".join(f"{t.sql}.{c.sql}" for c in t.columns)


def by_key(t: Table) -> str:
    return f"{t.sql}.{t.key.sql} = ?"


def lookup(t: Table, arg: str, run: str = "execute") -> str:
    sql = f"SELECT {selected(t)} FROM {t.sql} WHERE {by_key(t)}"
    return f"session.ttw__conn.{run}({sql!r}, ({arg},)).fetchall()"


def made_from(t: Table) -> list[str]:
    parts = [f"bool(row[{i}])" if c.kind == "bool" else f"row[{i}]" for i, c in enumerate(t.columns)]
    given = ", ".join(f"{c.name}={p}" for c, p in zip(t.columns, parts, strict=True))
    made = f"{t.cls}.model_construct" if t.validated else t.cls
    return [f"held = {made}({given})", f"held.{STORED} = True"]


def insert_lines(t: Table) -> list[str]:
    rest = [c for c in t.columns if not c.primary]
    verb = f"INSERT INTO {t.sql}"
    names = ", ".join(c.sql for c in rest)
    marks = ", ".join("?" for _ in rest)
    lines: list[str] = []
    if t.key.optional:
        sql = f"{verb} ({names}) VALUES ({marks})" if rest else f"{verb} DEFAULT VALUES"
        args = f", {values_of(rest, 'self')}" if rest else ""
        key = t.key.name
        lines += [f"    if self.{key} is None:", f"        cur = session.ttw__conn.ttw__later({sql!r}{args})"]
        lines += [f"        self.{key} = cur.lastrowid", f"        self.{STORED} = self.{key} is not None"]
        lines.append("        return")
    return lines


def update_lines(t: Table) -> list[str]:
    lines: list[str] = []
    for i, c in enumerate(t.columns):
        if not c.primary:
            sql = f"UPDATE {t.sql} SET {c.sql}=? WHERE {by_key(t)}"
            lines += [f"    if old[{i}] != {value_of(c, 'self')}:"]
            lines += [f"        session.ttw__conn.ttw__later({sql!r}, ({value_of(c, 'self')}, self.{t.key.name},))"]
    return lines


def add_method(t: Table) -> list[str]:
    names = ", ".join(c.sql for c in t.columns)
    marks = ", ".join("?" for _ in t.columns)
    insert = f"INSERT INTO {t.sql} ({names}) VALUES ({marks})"
    key = f"self.{t.key.name}"
    update = [f"stored: {row_hint(t)} = {lookup(t, key, 'ttw__later')}", "if stored:"]
    return [
        f"def ttw__sql_add(self: inout[Self], {SESSION}) -> None:",
        *insert_lines(t),
        f"    if self.{STORED}:",
        *indented([*update, "    old = stored[0]", *update_lines(t), "    return"], 2),
        f"    cur = session.ttw__conn.ttw__later({insert!r}, {values_of(t.columns, 'self')})",
        "    if cur.lastrowid is not None:",
        f"        self.{STORED} = True",
    ]


def refresh_method(t: Table) -> list[str]:
    lines = [
        f"def ttw__sql_refresh(self: inout[Self], {SESSION}) -> None:",
        f"    found: {row_hint(t)} = {lookup(t, f'self.{t.key.name}')}",
    ]
    lines += ["    if not found:", "        raise InvalidRequestError('Could not refresh instance: the row is gone')"]
    lines.append("    row = found[0]")
    for i, c in enumerate(t.columns):
        lines.append(f"    self.{c.name} = bool(row[{i}])" if c.kind == "bool" else f"    self.{c.name} = row[{i}]")
    return lines


def delete_method(t: Table) -> list[str]:
    sql = f"DELETE FROM {t.sql} WHERE {by_key(t)}"
    return [
        f"def ttw__sql_delete(self, {SESSION}) -> None:",
        f"    session.ttw__conn.ttw__later({sql!r}, (self.{t.key.name},))",
    ]


def method_nodes(t: Table) -> list[ast.stmt]:
    lines = [f"{STORED}: bool = False", "", *add_method(t), "", *refresh_method(t), "", *delete_method(t)]
    shell = "class SqlShell:\n" + "\n".join(indented(lines))
    [made] = built(shell, t.node)
    assert isinstance(made, ast.ClassDef)
    return made.body


def query_function(t: Table) -> list[str]:
    return [
        f"def {function_name(t.cls, 'rows')}(cursor: sqlite3.Cursor) -> list[{t.cls}]:",
        f"    found: {row_hint(t)} = cursor.fetchall()",
        f"    made: list[{t.cls}] = []",
        "    for row in found:",
        *indented(made_from(t), 2),
        "        made.append(held)",
        "    return made",
    ]


def pick_function(t: Table, pick: str) -> list[str]:
    result = t.cls if pick == "one" else f"{t.cls} | None"
    lines = [
        f"def {function_name(t.cls, pick)}(cursor: sqlite3.Cursor) -> {result}:",
        f"    found = {function_name(t.cls, 'rows')}(cursor)",
    ]
    if pick in SEVERAL:
        lines += ["    if len(found) > 1:", f"        raise MultipleResultsFound({SEVERAL[pick]!r})"]
    if pick == "one":
        lines += ["    if not found:", f"        raise NoResultFound({NOT_FOUND!r})"]
    else:
        lines += ["    if not found:", "        return None"]
    return [*lines, "    return found.pop(0)"]


def get_function(t: Table) -> list[str]:
    lines = [f"def {function_name(t.cls, 'get')}({SESSION}, key: {t.key.kind}) -> {t.cls} | None:"]
    lines += [f"    found: {row_hint(t)} = {lookup(t, 'key')}", "    if not found:", "        return None"]
    return [*lines, "    row = found[0]", *indented(made_from(t)), "    return held"]


def table_functions(t: Table) -> list[ast.stmt]:
    lines: list[str] = []
    for chunk in (query_function(t), *(pick_function(t, p) for p in PICKS)):
        lines += [*chunk, "", ""]
    lines += [*get_function(t), "", ""]
    return built("\n".join(lines), t.node)


OPENS = "(engine: SqlEngine) -> None:\n    conn = sqlite3.connect(engine.ttw__path)"


def create_function(tables: dict[str, Table], at: ast.AST) -> list[ast.stmt]:
    order = ordered(tables)
    made = [f"def ttw__sql_create_all{OPENS}"]
    for t in order:
        made += [f"    conn.execute({table_ddl(t, tables)!r})"]
        made += [f"    conn.execute({sql!r})" for sql in index_ddl(t)]
    made += ["    conn.commit()", "    conn.close()", "", "", f"def ttw__sql_drop_all{OPENS}"]
    made += [f"    conn.execute({f'DROP TABLE IF EXISTS {t.sql}'!r})" for t in reversed(order)]
    made += ["    conn.commit()", "    conn.close()"]
    return built("\n".join(made), at)


def prelude_nodes(at: ast.AST) -> list[ast.stmt]:
    return built(IMPORTS + PRELUDE, at)
