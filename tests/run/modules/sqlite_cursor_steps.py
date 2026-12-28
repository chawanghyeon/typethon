import sqlite3
import sys


def changed_while_read(conn: sqlite3.Connection) -> None:
    reading = conn.execute("SELECT id, name FROM jobs")
    first: tuple[int, str] | None = reading.fetchone()
    conn.execute("INSERT INTO jobs (name) VALUES (?)", ("late",))
    conn.execute("DELETE FROM jobs WHERE name = ?", ("c",))
    conn.commit()
    try:
        conn.execute("DROP TABLE jobs")
    except sqlite3.OperationalError as e:
        print(e)
    rest: list[tuple[int, str]] = reading.fetchall()
    print(first, rest)


def returning(conn: sqlite3.Connection) -> None:
    cur = conn.cursor()
    cur.execute("INSERT INTO nums VALUES (7), (8), (9) RETURNING n")
    first: tuple[int] | None = cur.fetchone()
    print(first, cur.rowcount)
    rest: list[tuple[int]] = cur.fetchall()
    print(rest, cur.rowcount)
    if sys.version_info < (3, 12):
        cur.executemany("INSERT INTO nums VALUES (?) RETURNING n", [(1,), (2,)])
        thrown: list[tuple[int]] = cur.fetchall()
        print(thrown)


def rowcount_of_a_failure(conn: sqlite3.Connection) -> None:
    cur = conn.cursor()
    try:
        cur.execute("INSERT INTO nums VALUES (7)")
    except sqlite3.IntegrityError as e:
        print(e, cur.rowcount)
    try:
        cur.executemany("INSERT INTO nums VALUES (?)", [(20,), (7,)])
    except sqlite3.IntegrityError as e:
        print(e, cur.rowcount)


def script_beside_rows(conn: sqlite3.Connection) -> None:
    cur = conn.cursor()
    cur.execute("INSERT INTO nums VALUES (30), (31)")
    cur.executescript("CREATE TABLE more (n INTEGER);")
    print(cur.rowcount)
    cur.execute("SELECT n FROM nums ORDER BY n DESC LIMIT 3")
    first: tuple[int] | None = cur.fetchone()
    cur.executescript("INSERT INTO more VALUES (1);")
    rest: list[tuple[int]] = cur.fetchmany(5)
    print(first, rest)


def many_of_with(conn: sqlite3.Connection) -> None:
    cur = conn.cursor()
    cur.executemany("WITH d(v) AS (SELECT ?) INSERT INTO more SELECT v * 10 FROM d", [(4,), (5,)])
    print(cur.rowcount, conn.in_transaction)
    rows: list[tuple[int]] = conn.execute("SELECT n FROM more ORDER BY n").fetchall()
    print(rows)


def failure_past_the_first_row(conn: sqlite3.Connection) -> None:
    cur = conn.execute("SELECT 'row ' || column1, abs(column1) FROM (VALUES (1), (-9223372036854775807 - 1))")
    try:
        row: tuple[str, int] | None = cur.fetchone()
        print(row)
    except sqlite3.Error as e:
        print(type(e).__name__, e)
    left: list[tuple[str, int]] = cur.fetchall()
    print(left)


def main() -> None:
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE jobs (id INTEGER PRIMARY KEY, name TEXT)")
    conn.execute("CREATE TABLE nums (n INTEGER UNIQUE)")
    conn.executemany("INSERT INTO jobs (name) VALUES (?)", [("a",), ("b",), ("c",), ("d",)])
    changed_while_read(conn)
    returning(conn)
    rowcount_of_a_failure(conn)
    script_beside_rows(conn)
    many_of_with(conn)
    failure_past_the_first_row(conn)
    conn.close()


if __name__ == "__main__":
    main()
