import sqlite3


def table(db: sqlite3.Connection) -> dict[str, int]:
    found: dict[str, int] = {}
    for a, b in db.execute("SELECT a, b FROM t ORDER BY a"):
        found[b] = a
    return found


def main() -> None:
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE t (a INTEGER, b TEXT)")
    db.executemany("INSERT INTO t VALUES (?, ?)", [(1, "x"), (2, "y"), (3, "z")])
    for a, b in db.execute("SELECT a, b FROM t"):
        print(a, b)
    cur = db.execute("SELECT a, b, a * 1.5 FROM t WHERE a > 1")
    for i, (a, b, c) in enumerate(cur):
        print(i, a, b, c)
    print([b for _, b in db.execute("SELECT a, b FROM t") if b != "x"])
    print({str(b): a for a, b in db.execute("SELECT a, b FROM t")}, table(db))
    try:
        for a, b in db.execute("SELECT a FROM t"):
            print(a, b)
    except ValueError as e:
        print("ValueError", e)
    for a, b in db.execute("SELECT a, b FROM t").fetchall():
        if a == 2:
            break
        print(a, b)
    else:
        print("no")


if __name__ == "__main__":
    main()
