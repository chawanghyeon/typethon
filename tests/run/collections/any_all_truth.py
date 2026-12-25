import re
from pathlib import Path


def first(name: str) -> str | None:
    return name or None


def main() -> None:
    xs = ["a", ""]
    print(any(xs), all(xs), any(x.strip() for x in xs), all([1, 0]), any({"a": 1}), all((2, 3)))
    print(any(re.search(p, "abc") for p in ["z", "b"]), any(first(x) for x in ["", ""]), all([[1], [2]]))
    print(any(Path(p) for p in ["a"]), any([0.0, 0.5]), all({3, 4}), any(x and len(x) for x in xs))


if __name__ == "__main__":
    main()
