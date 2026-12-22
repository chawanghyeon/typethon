import sqlite3


def count(conn: sqlite3.Connection) -> int:
    rows: list[tuple[int]] = conn.execute("SELECT COUNT(*) FROM log").fetchall()
    return rows[0][0]


def add(conn: sqlite3.Connection, note: str, fail: bool) -> None:
    with conn:
        conn.execute("INSERT INTO log (note) VALUES (?)", (note,))
        if fail:
            raise ValueError(note)


def main() -> None:
    conn = sqlite3.connect(":memory:")
    conn.executescript(
        "CREATE TABLE log (id INTEGER PRIMARY KEY, note TEXT UNIQUE); INSERT INTO log (note) VALUES ('boot');"
    )
    print(count(conn), conn.in_transaction)
    add(conn, "one", False)
    print(count(conn), conn.in_transaction)
    try:
        add(conn, "two", True)
    except ValueError as e:
        print("failed", e)
    print(count(conn), conn.in_transaction)
    try:
        add(conn, "one", False)
    except sqlite3.IntegrityError as e:
        print("integrity", e)
    print(count(conn), conn.in_transaction)
    conn.execute("INSERT INTO log (note) VALUES (?)", ("three",))
    print(conn.in_transaction)
    conn.rollback()
    print(count(conn), conn.in_transaction)
    with sqlite3.connect(":memory:") as other:
        other.execute("CREATE TABLE t (x INTEGER)")
        other.execute("INSERT INTO t VALUES (?)", (7,))
        print(other.in_transaction)
    print(other.in_transaction)
    other.close()
    auto = sqlite3.connect(":memory:", isolation_level=None)
    auto.execute("CREATE TABLE t (x INTEGER)")
    auto.execute("INSERT INTO t VALUES (?)", (1,))
    print(auto.in_transaction)
    auto.close()
    conn.close()


if __name__ == "__main__":
    main()
