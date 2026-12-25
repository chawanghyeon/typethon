import threading
from dataclasses import dataclass, field
from typing import Self

from typethon import inout


class Store:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._items: dict[str, int] = {}

    def add(self: inout[Self], key: str) -> int:
        with self._lock:
            self._items[key] = self._items.get(key, 0) + 1
            text = """a
    b"""
            # the new count
            return self._items[key] + len(text)


@dataclass
class Kept:
    n: int = 0
    guard: threading.RLock = field(default_factory=threading.RLock, repr=False)

    def seen(self) -> int:
        with self.guard:
            if self.n:
                return self.n
        return 1


LOCK = threading.Lock()


def main() -> None:
    s = Store()
    with LOCK:
        print(s.add("a"))
    print(s.add("a"), Kept(3).seen())


if __name__ == "__main__":
    main()
