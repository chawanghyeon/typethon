import json
import sys
import time
from collections import defaultdict
from collections.abc import Callable
from typing import Any

from typethon import own


class Limiter:
    def __init__(
        self, clock: own[Callable[[], float]] = time.monotonic, sleep: own[Callable[[float], None]] = time.sleep
    ) -> None:
        self.clock: Callable[[], float] = clock
        self.sleep: Callable[[float], None] = sleep

    def wait(self) -> bool:
        start = self.clock()
        self.sleep(0.001)
        return self.clock() > start


def read(text: str, load: Callable[[str], Any] = json.loads) -> str:
    return str(load(text))


def shown(values: list[dict[str, int]], show: Callable[[dict[str, int]], str]) -> list[str]:
    return [show(v) for v in values]


def main() -> None:
    print(Limiter().wait(), Limiter(lambda: 1.0).wait())
    print(read('{"a": [1, 2.5]}'), read("[]", json.loads), read("x", lambda text: [text]))
    print(shown([{"a": 1}, {}], json.dumps))
    print(sys.version_info.major, sys.version_info[0], sys.version_info[:1], sys.version_info.minor > 5)
    parts: defaultdict[str, bytes] = defaultdict(bytes)
    parts["a"] += b"x"
    parts["a"] += bytes("yé", encoding="utf-8")
    print(parts["b"], bytes("ab", "ascii"))
    print(parts, len(parts))


if __name__ == "__main__":
    main()
