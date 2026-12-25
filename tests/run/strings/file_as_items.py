import os
import tempfile
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Run:
    name: str
    started: float = field(default_factory=time.time)


def tail(path: Path, n: int) -> list[str]:
    with open(path) as f:
        return [line.rstrip("\n") for line in deque(f, maxlen=n)]


def head(path: Path, n: int) -> str:
    with open(path) as f:
        return "".join(next(f, "") for _ in range(n))


def read(path: str) -> str:
    try:
        with open(path) as f:
            return f.read()
    except OSError as e:
        return f"no {e.errno}"


def changed(name: str) -> str:
    try:
        os.remove(name)
    except OSError:
        return "nothing to remove"
    return "removed"


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        p = Path(folder) / "t.txt"
        p.write_text("a\nb\nc\nd\n")
        print(tail(p, 2), repr(head(p, 3)), repr(head(p, 9)), read(f"{folder}/none.txt"), changed(f"{folder}/none.txt"))
        with open(p) as f:
            header = next(f)
            print(repr(header), [x.strip() for x in f])
    print(Run("x").started > 1.7e9)


if __name__ == "__main__":
    main()
