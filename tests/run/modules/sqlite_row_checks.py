import sqlite3


def read(conn: sqlite3.Connection, sql: str) -> None:
    try:
        rows: list[tuple[int, str]] = conn.execute(sql).fetchall()
        print(rows)
    except sqlite3.DataError as e:
        print("DataError:", e)


def main() -> None:
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE t (id INTEGER, name TEXT)")
    conn.execute("INSERT INTO t VALUES (?, ?)", (1, "a"))
    conn.execute("INSERT INTO t VALUES (?, ?)", (2, "b"))
    read(conn, "SELECT id, name FROM t")
    read(conn, "SELECT id FROM t")
    read(conn, "SELECT id, name, id FROM t")
    read(conn, "SELECT name, id FROM t")
    read(conn, "SELECT id, NULL FROM t")
    read(conn, "SELECT id, name FROM t WHERE id > 5")
    reals: list[tuple[float]] = conn.execute("SELECT 1.5").fetchall()
    print(reals)
    try:
        ints: list[tuple[float]] = conn.execute("SELECT 1").fetchall()
        print(ints)
    except sqlite3.DataError as e:
        print("DataError:", e)
    one: tuple[int, str | None] | None = conn.execute("SELECT 3, NULL").fetchone()
    print(one)
    conn.close()


if __name__ == "__main__":
    main()
