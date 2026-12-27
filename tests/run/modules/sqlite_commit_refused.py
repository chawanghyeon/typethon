import sqlite3


def count(conn: sqlite3.Connection) -> int:
    rows: list[tuple[int]] = conn.execute("SELECT COUNT(*) FROM child").fetchall()
    return rows[0][0]


def main() -> None:
    conn = sqlite3.connect(":memory:")
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("CREATE TABLE parent (id INTEGER PRIMARY KEY)")
    conn.execute("CREATE TABLE child (p INTEGER REFERENCES parent(id) DEFERRABLE INITIALLY DEFERRED)")
    try:
        with conn:
            conn.execute("INSERT INTO child VALUES (?)", (99,))
            print("inserted", conn.in_transaction)
    except sqlite3.IntegrityError as e:
        print("IntegrityError", e)
    print(conn.in_transaction, count(conn))
    try:
        with conn:
            conn.execute("INSERT INTO parent VALUES (?)", (1,))
            conn.execute("INSERT INTO child VALUES (?)", (1,))
    except sqlite3.IntegrityError as e:
        print("again", e)
    print(conn.in_transaction, count(conn))
    conn.close()


if __name__ == "__main__":
    main()
