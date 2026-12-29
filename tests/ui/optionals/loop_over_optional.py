import sqlite3


def total(xs: list[int] | None) -> int:
    count = 0
    for x in xs:
        count += x
    return count


def doubled(found: dict[str, int] | None) -> list[int]:
    return [v * 2 for v in found.values()]


def names(rows: list[str] | None) -> list[str]:
    return [row.upper() for row in rows]


def columns(cur: sqlite3.Cursor) -> list[str]:
    return [d[0] for d in cur.description]


def main() -> None:
    conn = sqlite3.connect(":memory:")
    print(columns(conn.execute("SELECT 1 AS one, 2 AS two")))
    print(total([1, 2]), doubled({"a": 1}), names(["a"]))
    conn.close()


if __name__ == "__main__":
    main()
