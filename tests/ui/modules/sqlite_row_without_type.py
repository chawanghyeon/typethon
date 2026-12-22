import sqlite3


def main() -> None:
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE t (id INTEGER)")
    rows = conn.execute("SELECT id FROM t").fetchall()
    print(rows)
    conn.close()


if __name__ == "__main__":
    main()
