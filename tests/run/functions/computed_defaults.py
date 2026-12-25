from collections.abc import Callable
from datetime import timedelta
from pathlib import Path

from typethon import own

BASE = "data"


class Limits:
    def __init__(self, low: int, high: int) -> None:
        self.low: int = low
        self.high: int = high


def noted(name: str) -> str:
    print("made", name)
    return name.upper()


def under(name: str, root: Path = Path("a/b")) -> str:
    return str(root / name)


def warned(text: str, warn: Callable[[str], None] = lambda _: None) -> int:
    warn(text)
    return len(text)


def later(wait: timedelta = timedelta(minutes=5)) -> float:
    return wait.total_seconds()


def labelled(name: str = f"{BASE}-1", *, tag: str = noted("tag")) -> str:
    return f"{name}:{tag}"


def within(n: int, limits: Limits = Limits(1, 5)) -> bool:  # noqa: B008
    return limits.low <= n <= limits.high


class Client:
    def __init__(self, sleep: own[Callable[[int], int]] = lambda n: n * 2) -> None:
        self.sleep: Callable[[int], int] = sleep

    def wait(self, n: int, step: Callable[[int], int] = lambda n: n + 1) -> int:
        return self.sleep(step(n))


def main() -> None:
    print("start")
    print(under("x"), under("x", Path("c")))
    print(warned("one"), warned("two", print))
    print(later(), later(timedelta(seconds=2)))
    print(labelled(), labelled("n", tag="t"), labelled())
    print(within(3), within(9), within(9, Limits(8, 10)))
    print(Client().wait(3), Client(lambda n: -n).wait(3), Client().wait(3, lambda n: n))


if __name__ == "__main__":
    main()
