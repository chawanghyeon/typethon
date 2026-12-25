from pathlib import Path
from typing import Any


def main() -> None:
    d: dict[str, Any] = {"p": Path("a")}
    print(d)
    x: Any = Path("b")
    print(x)
    d["q"] = Path("c")
    print(repr(d["q"]))


if __name__ == "__main__":
    main()
