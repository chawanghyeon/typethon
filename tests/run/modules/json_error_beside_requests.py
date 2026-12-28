import json
from typing import Any

import requests


def read(text: str) -> str:
    try:
        value: Any = json.loads(text)
        return f"ok {value}"
    except json.JSONDecodeError as e:
        return f"{e.msg} at {e.pos}, line {e.lineno} column {e.colno}"


def main() -> None:
    with requests.Session() as session:
        print(len(session.cookies))
    for text in ('{"a": 1}', "[1,\n 2", "nope"):
        print(read(text))


if __name__ == "__main__":
    main()
