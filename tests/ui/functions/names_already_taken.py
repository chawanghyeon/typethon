import time
from collections.abc import Callable


class Packer:
    def __init__(self, parts: list[str]) -> None:
        self.parts: list[str] = parts

    def pack(self, list: list[str], format: str) -> str:
        found: list[str] = [format for _ in list]
        return f"{format}{list[0]}" + ",".join(list + found)


def joined(type: str, count: int) -> str:
    def again(n: int) -> str:
        return type * n

    return again(count) + type


def elapsed(start: int) -> int:
    time = 5
    time += start
    return time


def words(text: str) -> list[str]:
    str = text.split()
    return [w.upper() for w in str if w not in str[:1]]


def shouted(str: bytes) -> int:
    return len(str) + 1


def applied(measure: Callable[[bytes], int]) -> int:
    return measure(b"abc")


def main() -> None:
    packer = Packer(["a"])
    print(packer.pack(["b", "c"], format="x"), joined("ab", 2), joined(type="c", count=1))
    print(elapsed(2), words("one two three"), time.time() > 0)
    print(applied(shouted))


if __name__ == "__main__":
    main()
