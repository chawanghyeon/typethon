import json
import sqlite3
from typing import Any

from typethon import own


def matching(conn: sqlite3.Connection, name: str | None, least: int) -> list[tuple[int, str]]:
    sql = "SELECT id, name FROM people WHERE id >= ?"
    params: list[Any] = [least]
    if name is not None:
        sql += " AND name = ?"
        params.append(name)
    rows: list[tuple[int, str]] = conn.execute(sql + " ORDER BY id", params).fetchall()
    return rows


def count(conn: sqlite3.Connection, sql: str, params: tuple[Any, ...] = ()) -> int:
    found: tuple[int] | None = conn.execute(sql, params).fetchone()
    return 0 if found is None else found[0]


def attempt(conn: sqlite3.Connection, value: own[Any]) -> None:
    try:
        conn.execute("INSERT INTO people (name) VALUES (?)", (value,))
        print("stored")
    except (sqlite3.Error, OverflowError) as e:
        print(e)


def main() -> None:
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE people (id INTEGER PRIMARY KEY, name TEXT, score REAL, active INTEGER)")
    people = json.loads(
        '[{"name": "ann", "score": 1.5, "active": true}, {"name": "박", "score": null, "active": false}]'
    )
    for person in people:
        row = (person["name"], person["score"], person["active"])
        conn.execute("INSERT INTO people (name, score, active) VALUES (?, ?, ?)", row)
    named: dict[str, Any] = {"name": "cy", "score": 2, "active": True}
    conn.execute("INSERT INTO people (name, score, active) VALUES (:name, :score, :active)", named)
    batch: list[tuple[str, Any]] = [("di", person["score"]) for person in people]
    conn.executemany("INSERT INTO people (name, score) VALUES (?, ?)", batch)
    print(matching(conn, None, 2), matching(conn, "ann", 1))
    print(count(conn, "SELECT COUNT(*) FROM people"), count(conn, "SELECT COUNT(*) FROM people WHERE name=?", ("di",)))
    stored: list[tuple[str, float | None, int | None]] = conn.execute(
        "SELECT name, score, active FROM people ORDER BY id"
    ).fetchall()
    print(stored)
    for text in ("[1, 2]", '{"a": 1}', "123456789012345678901234567890", '"plain"', "null"):
        attempt(conn, json.loads(text))
    conn.close()


if __name__ == "__main__":
    main()
