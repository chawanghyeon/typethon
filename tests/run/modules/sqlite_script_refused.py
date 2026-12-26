import sqlite3


def main() -> None:
    db = sqlite3.connect(":memory:")
    db.execute("create table t(x integer)")
    db.commit()
    db.execute("insert into t values (1)")
    print("open before", db.in_transaction)
    try:
        db.executescript("select 1;\0x")
    except ValueError as e:
        print(type(e).__name__, e)
    print("open after", db.in_transaction)
    db.rollback()
    rows: list[tuple[int]] = db.execute("select count(*) from t").fetchall()
    print("rows after rollback", rows)


if __name__ == "__main__":
    main()
