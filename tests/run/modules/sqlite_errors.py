import sqlite3


def attempt(conn: sqlite3.Connection, sql: str) -> None:
    try:
        conn.execute(sql)
    except sqlite3.IntegrityError as e:
        print("IntegrityError:", e)
    except sqlite3.OperationalError as e:
        print("OperationalError:", e)
    except sqlite3.ProgrammingError as e:
        print("ProgrammingError:", e)
    except sqlite3.Error as e:
        print("Error:", e)


def main() -> None:
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE t (a INTEGER UNIQUE, b TEXT NOT NULL)")
    conn.execute("INSERT INTO t VALUES (?, ?)", (1, "x"))
    attempt(conn, "INSERT INTO t VALUES (1, 'y')")
    attempt(conn, "INSERT INTO t VALUES (2, NULL)")
    attempt(conn, "SELECT * FROM nope")
    attempt(conn, "SELEC 1")
    attempt(conn, "SELECT 1; SELECT 2")
    try:
        conn.execute("SELECT ?", (1, 2))
    except sqlite3.ProgrammingError as e:
        print(e)
    try:
        conn.execute("SELECT :a", {"b": 1})
    except sqlite3.ProgrammingError as e:
        print(e)
    try:
        conn.executemany("SELECT ?", [(1,)])
    except sqlite3.ProgrammingError as e:
        print(e)
    try:
        conn.execute("SELECT ?")
    except sqlite3.Error as e:
        print(e)
    conn.close()
    attempt(conn, "SELECT 1")
    try:
        conn.commit()
    except sqlite3.ProgrammingError as e:
        print(e)


if __name__ == "__main__":
    main()
