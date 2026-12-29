import sqlite3


def main() -> None:
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE reading (probe TEXT NOT NULL, level REAL, note TEXT)")
    name = "ph"
    db.execute("INSERT INTO reading VALUES (?, ?, ?)", (name, None, None))
    db.execute("INSERT INTO reading VALUES (?, ?, ?)", (name.upper(), 1.5, "ok"))
    try:
        db.execute("INSERT INTO reading VALUES (?, ?, ?)", (None, 2, name))
    except sqlite3.IntegrityError as e:
        print(e)
    rows: list[tuple[str, float | None, str | None]] = db.execute("SELECT * FROM reading ORDER BY probe").fetchall()
    print(rows, name)
    db.close()


if __name__ == "__main__":
    main()
