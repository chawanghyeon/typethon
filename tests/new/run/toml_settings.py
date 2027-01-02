import tomllib
from datetime import date, datetime
from decimal import Decimal
from typing import Any

TEXT = """
title = "café"
released = 2024-05-01
at = 2024-05-01T10:20:30Z
rates = [0.1, inf]

[server]
port = 8080
hosts = ["a", "b"]
"""


def main() -> None:
    whole = tomllib.loads(TEXT)
    title: str = whole["title"]
    released: date = whole["released"]
    at: datetime = whole["at"]
    server: dict[str, Any] = whole["server"]
    port: int = server["port"]
    hosts: list[str] = server["hosts"]
    print(title, released.year, at.isoformat(), port + 1, hosts)
    print(whole["rates"])
    exact = tomllib.loads("x = 0.10", parse_float=Decimal)
    x: Decimal = exact["x"]
    print(x + 1)
    try:
        tomllib.loads("a = [1,")
    except tomllib.TOMLDecodeError as error:
        print(error)


if __name__ == "__main__":
    main()
