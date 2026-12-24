import os
from pathlib import Path


def f(s: str) -> str:
    return s.strip()


def main() -> None:
    p = Path("a/b")
    print(f(p))
    s: str = p
    print(s, os.path.basename(p))
    xs: list[str] = [p]
    print(xs)


if __name__ == "__main__":
    main()
