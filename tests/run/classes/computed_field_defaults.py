from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path


@dataclass
class Options:
    name: str
    root: Path = Path("out")
    wait: timedelta = field(default=timedelta(seconds=3))
    show: Callable[[str], str] = lambda text: text.upper()


def main() -> None:
    plain = Options("a")
    print(str(plain.root), plain.wait, plain.show(plain.name))
    other = Options("b", Path("in"), timedelta(days=1), lambda text: text * 2)
    print(str(other.root), other.wait, other.show(other.name))


if __name__ == "__main__":
    main()
