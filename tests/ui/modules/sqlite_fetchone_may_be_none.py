import sqlite3


def main() -> None:
    db = sqlite3.connect(":memory:")
    left: tuple[int] = db.execute("SELECT 1").fetchone()
    print(left[0])
    db.close()


if __name__ == "__main__":
    main()
