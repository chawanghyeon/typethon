import sqlite3


def main() -> None:
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE people (id INTEGER PRIMARY KEY, name TEXT NOT NULL)")
    conn.executemany("INSERT INTO people (name) VALUES (?)", [("ann",), ("bob",), ("cy",)])
    for person in conn.execute("SELECT id, name FROM people ORDER BY id"):
        print(person[0], person[1])
    cur = conn.cursor()
    cur.execute("SELECT name FROM people ORDER BY id")
    print(cur.fetchone())
    for row in cur:
        print(row, row[0])
    print(list(conn.execute("SELECT id FROM people ORDER BY id")), [row for row in cur])
    conn.close()


if __name__ == "__main__":
    main()
