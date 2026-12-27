import sqlite3
from dataclasses import asdict, dataclass
from decimal import Decimal
from typing import Any


@dataclass
class Item:
    name: str
    price: Decimal


def main() -> None:
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE items (name TEXT, price TEXT)")
    values: dict[str, Any] = asdict(Item("a cup of coffee", Decimal("2.50")))
    try:
        conn.execute("INSERT INTO items (name, price) VALUES (?, ?)", (values["name"], values["price"]))
    except (TypeError, sqlite3.Error):
        print("refused")
    found: tuple[int] | None = conn.execute("SELECT COUNT(*) FROM items").fetchone()
    print(found)
    conn.close()


if __name__ == "__main__":
    main()
