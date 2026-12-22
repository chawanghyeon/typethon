import sqlite3


def main() -> None:
    conn = sqlite3.connect(":memory:")
    conn.execute("SELECT ?, ?", (1, [2]))
    conn.close()


if __name__ == "__main__":
    main()
