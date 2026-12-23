import copy
import json
from typing import Any


def main() -> None:
    data: Any = json.loads('{"names": ["a"]}')
    names: list[str] = data["names"]
    names.append("b")
    print(data["names"], names)


if __name__ == "__main__":
    main()
