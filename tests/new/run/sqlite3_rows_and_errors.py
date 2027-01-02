import json
import sqlite3
from typing import Any, NamedTuple


class Point(NamedTuple):
    x: int
    y: float


def attempt(conn: sqlite3.Connection, sql: str) -> None:
    try:
        print(conn.execute(sql).fetchall())
    except sqlite3.IntegrityError as error:
        print("IntegrityError", error, error.sqlite_errorcode, error.sqlite_errorname)
    except sqlite3.Error as error:
        print(type(error).__name__, error)


def unbound(conn: sqlite3.Connection) -> None:
    try:
        conn.execute("SELECT ?, ?", (1,))
    except sqlite3.ProgrammingError as error:
        print(error)
    try:
        conn.execute("SELECT :a", {"b": 1})
    except sqlite3.ProgrammingError as error:
        print(error)
    try:
        conn.execute("SELECT ?", {"b": 1})
    except sqlite3.ProgrammingError as error:
        print(error)
    try:
        conn.execute("SELECT ?", "ab")
    except sqlite3.ProgrammingError as error:
        print(error)
    try:
        conn.executemany("SELECT ?", [(1,)])
    except sqlite3.ProgrammingError as error:
        print(error)


def rows(conn: sqlite3.Connection) -> None:
    for name, score in conn.execute("SELECT name, score FROM people ORDER BY id"):
        print(name, score)
    cur = conn.execute("SELECT id, name, score FROM people ORDER BY id")
    print(cur.description)
    first = cur.fetchone()
    if first is not None:
        print(first, len(first), first[1], first[-1], first == first)
    print(cur.fetchmany(1), cur.fetchmany(5), cur.fetchone(), cur.fetchall())
    typed: list[tuple[int, str, float | None]] = conn.execute("SELECT id, name, score FROM people").fetchall()
    print(typed, sum(row[0] for row in typed))
    one: tuple[int] | None = conn.execute("SELECT COUNT(*) FROM people").fetchone()
    print(one)
    texts = [row[0] for row in conn.execute("SELECT name FROM people")]
    print(texts, {str(name): at for at, name in conn.execute("SELECT id, name FROM people")})


def named(conn: sqlite3.Connection) -> None:
    conn.row_factory = sqlite3.Row
    for row in conn.execute("SELECT id, name AS 'full name' FROM people ORDER BY id"):
        print(row["full name"], row["ID"], row[0], row.keys(), dict(row), list(row), tuple(row), len(row))
    row = conn.execute("SELECT 1 AS one").fetchone()
    if row is not None:
        try:
            print(row["two"])
        except IndexError as error:
            print(error)
    found: sqlite3.Row | None = conn.execute("SELECT 1 WHERE 0").fetchone()
    print(found is None)
    print(json.dumps([dict(row) for row in conn.execute("SELECT * FROM people").fetchall()]))


def values(conn: sqlite3.Connection) -> None:
    conn.execute("CREATE TABLE mixed (a, b, c, d, e)")
    conn.execute("INSERT INTO mixed VALUES (?, ?, ?, ?, ?)", (None, True, 1.5, b"\x00\xff", "é"))
    parts: list[int | str | None] = [1, "x", None, 4, 5]
    conn.execute("INSERT INTO mixed VALUES (?, ?, ?, ?, ?)", parts)
    made: dict[str, Any] = {"a": 1, "b": "b", "c": None, "d": 2.5, "e": False}
    conn.execute("INSERT INTO mixed VALUES (:a, :b, :c, :d, :e)", made)
    conn.execute("INSERT INTO mixed (a, b) VALUES (?, ?)", Point(1, 2.0))
    print(conn.execute("SELECT * FROM mixed").fetchall())
    blob: tuple[bytes] | None = conn.execute("SELECT d FROM mixed").fetchone()
    print(blob)


def main() -> None:
    conn = sqlite3.connect(":memory:")
    cur = conn.cursor()
    print(cur.lastrowid, cur.rowcount, cur.arraysize, cur.fetchone(), cur.description)
    cur.execute("CREATE TABLE people (id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, score REAL)")
    print(conn.in_transaction, conn.total_changes, repr(conn.isolation_level))
    cur.execute("INSERT INTO people (name, score) VALUES (?, ?)", ("ann", 1.5))
    print(cur.lastrowid, cur.rowcount, conn.in_transaction)
    batch: list[tuple[str, float | None]] = [("박", None), ("bo", 2.0)]
    cur.executemany("INSERT INTO people (name, score) VALUES (?, ?)", batch)
    cur.executemany("INSERT INTO people (name) VALUES (?)", ((text,) for text in ("x", "y")))
    print(cur.rowcount, conn.total_changes)
    conn.commit()
    conn.execute("DELETE FROM people WHERE id > 3")
    conn.rollback()
    conn.execute("DELETE FROM people WHERE id > ?", (3,))
    with conn:
        conn.execute("UPDATE people SET score = 0.5 WHERE score IS NULL")
    try:
        with conn:
            conn.execute("DELETE FROM people")
            raise ValueError("no")
    except ValueError as error:
        print(error, conn.execute("SELECT COUNT(*) FROM people").fetchall())
    for sql in (
        "INSERT INTO people VALUES (1, 'z', 0)", "INSERT INTO people (name) VALUES (NULL)", "SELECT * FROM nope",
        "SELEC 1", "SELECT 1; SELECT 2", "-- nothing", "", "SELECT 1; -- x", "SELECT 'a\0'",
        "INSERT INTO people (name) VALUES ('new') RETURNING id, name", "SELECT CAST(x'ff41' AS TEXT) AS q",
    ):
        attempt(conn, sql)
    unbound(conn)
    rows(conn)
    values(conn)
    named(conn)
    conn.executescript("CREATE TABLE t (n); INSERT INTO t VALUES (1); INSERT INTO t VALUES (2); -- end")
    copy = sqlite3.connect(":memory:")
    conn.backup(copy)
    print(copy.execute("SELECT SUM(n) FROM t").fetchall())
    copy.close()
    conn.close()
    conn.close()
    attempt(conn, "SELECT 1")
    try:
        conn.commit()
    except sqlite3.ProgrammingError as error:
        print(error)
    try:
        sqlite3.connect("/nowhere/x.db")
    except sqlite3.OperationalError as error:
        print(error, error.sqlite_errorcode == sqlite3.SQLITE_CANTOPEN)


if __name__ == "__main__":
    main()
