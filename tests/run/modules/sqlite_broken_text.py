import sqlite3


def attempt(conn: sqlite3.Connection, sql: str) -> None:
    try:
        row: tuple[str] | None = conn.execute(sql).fetchone()
        print("nothing raised", row)
    except sqlite3.OperationalError as e:
        print("OperationalError:", ascii(str(e)))
    except UnicodeDecodeError as e:
        print("UnicodeDecodeError:", e)


def main() -> None:
    conn = sqlite3.connect(":memory:")
    attempt(conn, "SELECT json_extract('{}', CAST(x'ff' AS TEXT))")
    attempt(conn, "SELECT CAST(x'41e9' AS TEXT)")
    attempt(conn, "SELECT CAST(x'e9e9e9' AS TEXT) AS \"é\"")
    attempt(conn, "SELECT CAST(x'41e9' AS TEXT) || '" + "가" * 100 + "' AS c")
    try:
        conn.execute("SELECT :" + "가" * 400, {"b": 1})
    except sqlite3.ProgrammingError as e:
        print(str(e)[-1], len(str(e)))


if __name__ == "__main__":
    main()
