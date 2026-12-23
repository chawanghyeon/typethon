import ast

from typethon.middle.natives import built
from typethon.stdlib.sql.tables import Column, Table, function_name, index_ddl, ordered, table_ddl

IMPORTS = "from typing import Self\nfrom typethon import inout\n"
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


class SqlEngine:
    def __init__(self, url: str) -> None:
        if not url.startswith("sqlite:///") or url == "sqlite:///" or url == "sqlite:///:memory:":
            raise ArgumentError("only sqlite:///FILE urls are supported")
        self.path = url[10:]


class Session:
    def __init__(self, engine: SqlEngine) -> None:
        self.conn = sqlite3.connect(engine.path)

    def commit(self) -> None:
        self.conn.commit()

    def rollback(self) -> None:
        self.conn.rollback()

    def flush(self) -> None:
        pass

    def close(self: inout[Self]) -> None:
        self.conn.close()
"""
SESSION = "session: Session"
NOT_FOUND = "No row was found when one() was called"
SEVERAL = "Multiple rows were found when exactly one was required"
PICKS = ("first", "one", "one_or_none")


def indented(lines: list[str], by: int) -> list[str]:
    return [" " * by + line if line else line for line in lines]


def value_of(c: Column, owner: str) -> str:
    return f"int({owner}.{c.name})" if c.kind == "bool" else f"{owner}.{c.name}"


def values_of(columns: list[Column], owner: str) -> str:
    return "(" + ", ".join(value_of(c, owner) for c in columns) + ",)"


def row_hint(t: Table) -> str:
    return "list[tuple[" + ", ".join(c.read_type for c in t.columns) + "]]"


def selected(t: Table) -> str:
    return ", ".join(f"{t.name}.{c.name}" for c in t.columns)


def by_key(t: Table) -> str:
    return f"{t.name}.{t.key.name} = ?"


def lookup(t: Table, arg: str) -> str:
    sql = f"SELECT {selected(t)} FROM {t.name} WHERE {by_key(t)}"
    return f"session.conn.execute({sql!r}, ({arg},)).fetchall()"


def made_from(t: Table, row: str) -> str:
    parts = [f"bool({row}[{i}])" if c.kind == "bool" else f"{row}[{i}]" for i, c in enumerate(t.columns)]
    return f"{t.cls}(" + ", ".join(f"{c.name}={p}" for c, p in zip(t.columns, parts, strict=True)) + ")"


def insert_lines(t: Table) -> list[str]:
    rest = [c for c in t.columns if not c.primary]
    verb = f"INSERT INTO {t.name}"
    names = ", ".join(c.name for c in rest)
    marks = ", ".join("?" for _ in rest)
    lines: list[str] = []
    if t.key.optional:
        sql = f"{verb} ({names}) VALUES ({marks})" if rest else f"{verb} DEFAULT VALUES"
        args = f", {values_of(rest, 'self')}" if rest else ""
        key = t.key.name
        lines += [f"    if self.{key} is None:", f"        cur = session.conn.execute({sql!r}{args})"]
        lines += [f"        self.{key} = cur.lastrowid", "        return"]
    return lines


def update_lines(t: Table) -> list[str]:
    lines: list[str] = []
    for i, c in enumerate(t.columns):
        if not c.primary:
            sql = f"UPDATE {t.name} SET {c.name}=? WHERE {by_key(t)}"
            lines += [f"    if old[{i}] != {value_of(c, 'self')}:"]
            lines += [f"        session.conn.execute({sql!r}, ({value_of(c, 'self')}, self.{t.key.name},))"]
    return lines


def add_method(t: Table) -> list[str]:
    names = ", ".join(c.name for c in t.columns)
    marks = ", ".join("?" for _ in t.columns)
    insert = f"INSERT INTO {t.name} ({names}) VALUES ({marks})"
    receiver = "self: inout[Self]" if t.key.optional else "self"
    lines = [f"def sql_add({receiver}, {SESSION}) -> None:", *insert_lines(t)]
    lines += [f"    stored: {row_hint(t)} = {lookup(t, f'self.{t.key.name}')}", "    if not stored:"]
    lines += [f"        session.conn.execute({insert!r}, {values_of(t.columns, 'self')})", "        return"]
    return [*lines, "    old = stored[0]", *update_lines(t)]


def refresh_method(t: Table) -> list[str]:
    lines = [
        f"def sql_refresh(self: inout[Self], {SESSION}) -> None:",
        f"    found: {row_hint(t)} = {lookup(t, f'self.{t.key.name}')}",
    ]
    lines += ["    if not found:", "        raise InvalidRequestError('Could not refresh instance: the row is gone')"]
    lines.append("    row = found[0]")
    for i, c in enumerate(t.columns):
        lines.append(f"    self.{c.name} = bool(row[{i}])" if c.kind == "bool" else f"    self.{c.name} = row[{i}]")
    return lines


def delete_method(t: Table) -> list[str]:
    sql = f"DELETE FROM {t.name} WHERE {by_key(t)}"
    return [f"def sql_delete(self, {SESSION}) -> None:", f"    session.conn.execute({sql!r}, (self.{t.key.name},))"]


def method_nodes(t: Table) -> list[ast.stmt]:
    lines = [*add_method(t), "", *refresh_method(t), "", *delete_method(t)]
    shell = "class SqlShell:\n" + "\n".join(indented(lines, 4))
    [made] = built(shell, t.node)
    assert isinstance(made, ast.ClassDef)
    return made.body


def query_function(t: Table) -> list[str]:
    return [
        f"def {function_name(t.cls, 'rows')}(cursor: sqlite3.Cursor) -> list[{t.cls}]:",
        f"    found: {row_hint(t)} = cursor.fetchall()",
        f"    return [{made_from(t, 'r')} for r in found]",
    ]


def pick_function(t: Table, pick: str) -> list[str]:
    result = t.cls if pick == "one" else f"{t.cls} | None"
    lines = [
        f"def {function_name(t.cls, pick)}(cursor: sqlite3.Cursor) -> {result}:",
        f"    found = {function_name(t.cls, 'rows')}(cursor)",
    ]
    if pick != "first":
        lines += ["    if len(found) > 1:", f"        raise MultipleResultsFound({SEVERAL!r})"]
    if pick == "one":
        lines += ["    if not found:", f"        raise NoResultFound({NOT_FOUND!r})"]
    else:
        lines += ["    if not found:", "        return None"]
    return [*lines, "    return found.pop(0)"]


def get_function(t: Table) -> list[str]:
    lines = [f"def {function_name(t.cls, 'get')}({SESSION}, key: {t.key.kind}) -> {t.cls} | None:"]
    lines += [f"    found: {row_hint(t)} = {lookup(t, 'key')}", "    if not found:", "        return None"]
    return [*lines, "    row = found[0]", f"    return {made_from(t, 'row')}"]


def table_functions(t: Table) -> list[ast.stmt]:
    lines: list[str] = []
    for chunk in (query_function(t), *(pick_function(t, p) for p in PICKS)):
        lines += [*chunk, "", ""]
    lines += [*get_function(t), "", ""]
    return built("\n".join(lines), t.node)


def create_function(tables: dict[str, Table], at: ast.AST) -> list[ast.stmt]:
    order = ordered(tables)
    made = ["def sql_create_all(engine: SqlEngine) -> None:", "    conn = sqlite3.connect(engine.path)"]
    for t in order:
        made += [f"    conn.execute({table_ddl(t, tables)!r})"]
        made += [f"    conn.execute({sql!r})" for sql in index_ddl(t)]
    made += ["    conn.commit()", "    conn.close()", "", "", "def sql_drop_all(engine: SqlEngine) -> None:"]
    made += ["    conn = sqlite3.connect(engine.path)"]
    made += [f"    conn.execute({f'DROP TABLE IF EXISTS {t.name}'!r})" for t in reversed(order)]
    made += ["    conn.commit()", "    conn.close()"]
    return built("\n".join(made), at)


def prelude_nodes(at: ast.AST) -> list[ast.stmt]:
    return built(IMPORTS + PRELUDE, at)
