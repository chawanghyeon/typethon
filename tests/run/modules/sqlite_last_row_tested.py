import sqlite3


def main() -> None:
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, name TEXT)")
    cur = con.cursor()
    last = cur.lastrowid
    print(last)
    for name in ["a", "b"]:
        cur.execute("INSERT INTO t (name) VALUES (?)", (name,))
        if cur.lastrowid is not None:
            print(cur.lastrowid + 1)
    n: int = cur.lastrowid if cur.lastrowid is not None else 0
    print(n, cur.lastrowid or 7)
    if cur.lastrowid is None:
        print("none")
    else:
        print(cur.lastrowid * 2)


if __name__ == "__main__":
    main()
