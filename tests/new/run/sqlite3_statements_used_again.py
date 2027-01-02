import sqlite3


def main() -> None:
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE t (n INTEGER UNIQUE)")
    for at in range(300):
        conn.execute(f"INSERT INTO t VALUES ({at})")
    one = conn.cursor()
    two = conn.cursor()
    one.execute("SELECT n FROM t ORDER BY n")
    print(one.fetchone())
    two.execute("SELECT n FROM t ORDER BY n")
    print(two.fetchone(), one.fetchone(), two.fetchone())
    for _ in range(3):
        try:
            conn.execute("INSERT INTO t VALUES (?)", (5,))
        except sqlite3.IntegrityError as error:
            print(error)
    conn.execute("INSERT INTO t VALUES (?)", (1000,))
    conn.execute("ALTER TABLE t ADD COLUMN more TEXT")
    print(conn.execute("SELECT * FROM t WHERE n = 1").fetchall())
    for _ in range(2):
        row = conn.execute("SELECT * FROM t WHERE n = 1")
        print(row.fetchall(), row.description)
    conn.execute("ALTER TABLE t ADD COLUMN again TEXT")
    row = conn.execute("SELECT * FROM t WHERE n = 1")
    print(row.fetchall(), row.description)
    for _ in range(2):
        print(conn.execute("-- nothing").fetchall())
    one.close()
    print(two.fetchone())
    conn.commit()
    two.fetchall()
    conn.execute("DROP TABLE t")
    conn.close()
    try:
        two.fetchone()
    except sqlite3.ProgrammingError as error:
        print(error)


if __name__ == "__main__":
    main()
