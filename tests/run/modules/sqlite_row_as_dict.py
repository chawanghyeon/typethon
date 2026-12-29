import sqlite3
from typing import Any


def opened() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE a (id INTEGER, name TEXT, tags TEXT)")
    conn.execute("INSERT INTO a VALUES (1, 'x', '[1]')")
    return conn


def find(name: str) -> dict[str, Any]:
    conn = opened()
    row = conn.execute("SELECT * FROM a WHERE name = ?", (name,)).fetchone()
    if not row or row["name"] != name:
        raise ValueError("none")
    return dict(row)


def every() -> list[dict[str, Any]]:
    return [dict(r) for r in opened().execute("SELECT * FROM a").fetchall()]


def main() -> None:
    print(find("x"), every())


if __name__ == "__main__":
    main()
