import sqlite3
from typing import NamedTuple


class User(NamedTuple):
    id: int
    name: str


def main() -> None:
    conn = sqlite3.connect(":memory:")
    users: list[User] = conn.execute("SELECT 1, 'a'").fetchall()
    print(users)
    conn.close()


if __name__ == "__main__":
    main()
