from dataclasses import dataclass
from pathlib import Path


@dataclass
class Job:
    source: str | Path


def show(p: str | Path) -> None:
    print(p)
    print(repr(p))
    print([p])


def main() -> None:
    show("a/b")
    print(Job("a"))


if __name__ == "__main__":
    main()
