import sqlite3
from typing import Any


def has(conn: sqlite3.Connection, name: str, score: float) -> bool:
    row = conn.execute("SELECT score FROM people WHERE name = ?", (name,)).fetchone()
    if row is None:
        return False
    return row[0] == score


def names(conn: sqlite3.Connection) -> list[str]:
    rows = conn.execute("SELECT name, score FROM people ORDER BY id").fetchall()
    return [row[0] for row in rows]


def scalar(conn: sqlite3.Connection, sql: str) -> Any:  # noqa: ANN401
    return conn.execute(sql).fetchone()[0]


def pairs(conn: sqlite3.Connection) -> list[tuple[Any, ...]]:
    rows: list[tuple[Any, ...]] = conn.execute("SELECT name, score FROM people ORDER BY id").fetchall()
    return rows


def main() -> None:
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE people (id INTEGER PRIMARY KEY, name TEXT NOT NULL, score REAL)")
    batch: list[tuple[str, float | None]] = [("ann", 1.5), ("박", None), ("a name of more than thirteen bytes", 0.5)]
    conn.executemany("INSERT INTO people (name, score) VALUES (?, ?)", batch)
    print(has(conn, "ann", 1.5), has(conn, "ann", 2.0), has(conn, "cy", 1.5))
    print(names(conn), scalar(conn, "SELECT COUNT(*) FROM people"))
    print(pairs(conn))
    cur = conn.execute("SELECT id, name, score FROM people ORDER BY id")
    first = cur.fetchone()
    print(first, len(first), first[1], first[-1])
    print(cur.fetchmany(5), cur.fetchone(), cur.fetchall())
    for name, score in conn.execute("SELECT name, score FROM people ORDER BY id").fetchall():
        print(name, score)
    print({str(name): score for name, score in conn.execute("SELECT name, score FROM people").fetchall()})
    typed: tuple[int, Any] | None = conn.execute("SELECT id, score FROM people WHERE id = 2").fetchone()
    print(typed)
    try:
        print(scalar(conn, "SELECT 1 WHERE 0"))
    except TypeError as e:
        print(e)
    try:
        print(first[7])
    except IndexError as e:
        print(e)
    count: int = scalar(conn, "SELECT COUNT(*) FROM people")
    print(count + 1)
    conn.close()


if __name__ == "__main__":
    main()
