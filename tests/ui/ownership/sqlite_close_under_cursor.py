import sqlite3


def main() -> None:
    conn = sqlite3.connect(":memory:")
    cur = conn.execute("SELECT 1")
    conn.close()
    rows: list[tuple[int]] = cur.fetchall()
    print(rows)


if __name__ == "__main__":
    main()
