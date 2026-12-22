import sqlite3


def load(conn: sqlite3.Connection) -> list[tuple[int, str, float | None]]:
    rows: list[tuple[int, str, float | None]] = conn.execute(
        "SELECT id, name, score FROM people ORDER BY id"
    ).fetchall()
    return rows


def main() -> None:
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE people (id INTEGER PRIMARY KEY, name TEXT NOT NULL, score REAL)")
    conn.execute("INSERT INTO people (name, score) VALUES (?, ?)", ("ann", 1.5))
    bob: tuple[str, float | None] = ("bob", None)
    conn.execute("INSERT INTO people (name, score) VALUES (?, ?)", bob)
    cur = conn.execute("INSERT INTO people (name, score) VALUES (:name, :score)", {"name": "cy", "score": "3.25"})
    print(cur.lastrowid, cur.rowcount)
    batch: list[tuple[str, float | None]] = [("di", 4.5), ("ed", None), ("fay", 0.5)]
    conn.executemany("INSERT INTO people (name, score) VALUES (?, ?)", batch)
    print(conn.in_transaction)
    conn.commit()
    print(conn.in_transaction)
    for uid, name, score in load(conn):
        print(uid, name, score)
    first: tuple[int, str] | None = conn.execute("SELECT id, name FROM people WHERE name = ?", ("bob",)).fetchone()
    print(first)
    missing: tuple[int, str] | None = conn.execute("SELECT id, name FROM people WHERE id = ?", (99,)).fetchone()
    print(missing)
    ids = conn.execute("SELECT id FROM people ORDER BY id")
    part: list[tuple[int]] = ids.fetchmany(2)
    print(part)
    rest: list[tuple[int]] = ids.fetchall()
    print(rest)
    done: tuple[int] | None = ids.fetchone()
    print(done)
    update = conn.execute("UPDATE people SET score = ? WHERE score IS NULL", (0.0,))
    print(update.rowcount, conn.total_changes)
    select = conn.execute("SELECT name FROM people")
    print(select.rowcount)
    names: list[tuple[str]] = select.fetchall()
    print(len(names), names[0][0])
    conn.close()


if __name__ == "__main__":
    main()
