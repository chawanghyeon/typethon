import ast
import sqlite3
from datetime import date


class Other:
    pass


def main() -> None:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = Other
    conn.row_factory = lambda cursor, row: row
    conn.row_factory = None
    conn.execute("SELECT ?", (date(2020, 1, 2),))
    conn.create_function("f", 1, abs)
    total = conn.execute("SELECT 1").fetchone()[0] + 1
    print(total, ast.parse("1"))


if __name__ == "__main__":
    main()
