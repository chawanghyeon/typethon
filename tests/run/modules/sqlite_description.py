import sqlite3
from typing import Any


def columns(cur: sqlite3.Cursor) -> list[str]:
    described = cur.description
    return [] if described is None else [d[0] for d in described]


def as_dicts(conn: sqlite3.Connection, sql: str) -> list[dict[str, Any]]:
    cur = conn.execute(sql)
    names = columns(cur)
    return [dict(zip(names, row, strict=True)) for row in cur.fetchall()]


def main() -> None:
    conn = sqlite3.connect(":memory:")
    cur = conn.cursor()
    print(cur.description, columns(cur))
    cur.execute("CREATE TABLE t (id INTEGER, name TEXT)")
    print(cur.description)
    cur.execute("INSERT INTO t VALUES (?, ?)", (1, "é"))
    print(cur.description)
    cur.executemany("INSERT INTO t VALUES (?, ?)", [(2, "b"), (3, "c")])
    print(cur.description)
    cur.execute('SELECT id, name AS "한글 [x]", 1 + 1 FROM t')
    print(cur.description)
    cur.fetchall()
    print(columns(cur))
    cur.execute("SELECT * FROM t WHERE id > 9")
    print(columns(cur), cur.fetchall())
    print([d[0] for d in conn.execute("SELECT * FROM t LIMIT 0").description or ()])
    try:
        cur.execute("SELECT nope FROM t")
    except sqlite3.OperationalError as e:
        print(e, cur.description)
    print(as_dicts(conn, "SELECT * FROM t ORDER BY id"))
    conn.close()


if __name__ == "__main__":
    main()
