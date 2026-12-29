import sqlite3
from collections.abc import Generator
from contextlib import contextmanager


@contextmanager
def ledger() -> Generator[sqlite3.Connection]:
    conn = sqlite3.connect(":memory:")
    try:
        conn.execute("create table t (n int)")
        yield conn
        conn.commit()
    except ValueError:
        conn.rollback()
        raise
    finally:
        conn.close()
        print("closed")


def main() -> None:
    with ledger() as conn:
        conn.execute("insert into t values (?)", (3,))
        rows: list[tuple[int]] = conn.execute("select n from t").fetchall()
        print(rows)
        with conn:
            conn.execute("insert into t values (5)")
        print(conn.execute("select count(*) from t").fetchone())
    try:
        with ledger() as conn:
            conn.execute("insert into t values (4)")
            raise ValueError("no")
    except ValueError as e:
        print(e)


if __name__ == "__main__":
    main()
