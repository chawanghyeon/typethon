import sqlite3
from typing import Any


def connected() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    return conn


def shown(row: sqlite3.Row) -> str:
    return f"{row['name']}: {row['score'] or 0.0}"


def named(conn: sqlite3.Connection, name: str) -> Any:  # noqa: ANN401
    row = conn.execute("SELECT id, score FROM people WHERE name = ?", (name,)).fetchone()
    if row is None:
        return None
    return row["score"]


def tables(conn: sqlite3.Connection) -> set[str]:
    rows = conn.execute("PRAGMA table_info(people)").fetchall()
    return {str(row["name"] if isinstance(row, sqlite3.Row) else row[1]) for row in rows}


def records(conn: sqlite3.Connection, sql: str, params: list[Any]) -> list[dict[str, Any]]:
    return [dict(row) for row in conn.execute(sql, params).fetchall()]


def main() -> None:
    conn = connected()
    conn.execute("CREATE TABLE people (id INTEGER PRIMARY KEY, name TEXT NOT NULL, score REAL)")
    batch: list[tuple[str, float | None]] = [("ann", 1.5), ("박", None), ("a name of more than thirteen bytes", 0.5)]
    conn.executemany("INSERT INTO people (name, score) VALUES (?, ?)", batch)
    print([shown(row) for row in conn.execute("SELECT name, score FROM people ORDER BY id")])
    print(named(conn, "ann"), named(conn, "박"), named(conn, "cy"))
    print(sorted(tables(conn)))
    print(records(conn, "SELECT id, name FROM people WHERE id > ? ORDER BY id", [1]))
    for row in conn.execute("SELECT name AS 'full name', id FROM people ORDER BY id LIMIT 2"):
        print(row["full name"], row["ID"], row[0], row[-1], len(row), row.keys(), list(row))
    cur = conn.execute("SELECT id FROM people ORDER BY id")
    first = cur.fetchone()
    print(first["id"] if first else 0, [row["id"] for row in cur.fetchmany(1)], [row[0] for row in cur])
    print(cur.fetchone() is None)
    for row in conn.execute("SELECT 1 AS one"):
        try:
            print(row["two"])
        except IndexError as e:
            print(e)
    conn.close()
    plain = sqlite3.connect(":memory:")
    for row in plain.execute("SELECT 1 AS one"):
        print(isinstance(row, sqlite3.Row), row[0])
        try:
            print(row["one"])
        except TypeError as e:
            print(e)
    plain.close()


if __name__ == "__main__":
    main()
