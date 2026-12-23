import os
import sys
from collections.abc import Callable
from dataclasses import dataclass
from typing import Never, NoReturn


class Failure(Exception):
    pass


def fail(message: str) -> NoReturn:
    raise Failure(message)


def usage(code: int) -> Never:
    if code > 1:
        raise SystemExit(code)
    else:
        sys.exit(code)


def through(message: str) -> NoReturn:
    print("through", message)
    fail(message)


def sized(xs: list[int], limit: int) -> int:
    if len(xs) <= limit:
        return len(xs)
    fail(f"{len(xs)} is too many")


def assigned(kind: str) -> str:
    if kind == "a":
        found = "first"
    elif kind == "b":
        found = "second"
    else:
        through(f"no kind {kind}")
    return found.upper()


def narrowed(x: int | None) -> int:
    if x is None:
        fail("nothing")
    return x + 1


def caught(text: str) -> int:
    try:
        n = int(text)
    except ValueError:
        fail(f"{text!r} is no number")
    return n


def moved(xs: list[str], stop: bool) -> list[str]:
    kept = [*xs, "end"]
    if stop:
        taken = kept
        fail(f"stopped with {len(taken)}")
    return kept


def grown(given: list[int]) -> int:
    xs, total = [*given], 0
    for x in xs:
        if x < 0:
            xs.clear()
            fail("negative")
        total += x
    return total


@dataclass
class Reader:
    path: str

    def error(self, line: int) -> NoReturn:
        raise Failure(f"{self.path}:{line}")

    def number(self, text: str, line: int) -> int:
        if text.isdigit():
            return int(text)
        self.error(line)


def nested(n: int) -> int:
    def stop() -> NoReturn:
        fail(f"nested {n}")

    if n > 2:
        return n
    stop()


def with_handler(n: int, stop: Callable[[str], NoReturn]) -> int:
    if n > 0:
        return n
    stop("handled")


def exits_by(kind: int) -> int:
    if kind == 0:
        return 0
    if kind == 1:
        os._exit(3)
    if kind == 2:
        os.abort()
    usage(kind)


def closed() -> int:
    try:
        fail("inside")
    except Failure as e:
        print("caught", e)
    finally:
        print("closed")
    return 1


def attempt(run: Callable[[], str]) -> None:
    try:
        print(run())
    except Failure as e:
        print("failure:", e)


def main() -> None:
    attempt(lambda: str(sized([1, 2], 2)))
    attempt(lambda: str(sized([1, 2, 3], 2)))
    attempt(lambda: assigned("b"))
    attempt(lambda: assigned("c"))
    attempt(lambda: str(narrowed(4)))
    attempt(lambda: str(narrowed(None)))
    attempt(lambda: str(caught("12")))
    attempt(lambda: str(caught("x")))
    attempt(lambda: str(moved(["a"], False)))
    attempt(lambda: str(moved(["a"], True)))
    attempt(lambda: str(grown([1, 2])))
    attempt(lambda: str(grown([1, -2])))
    attempt(lambda: str(Reader("f").number("7", 1)))
    attempt(lambda: str(Reader("f").number("y", 2)))
    attempt(lambda: str(nested(3)))
    attempt(lambda: str(nested(1)))
    attempt(lambda: str(with_handler(5, fail)))
    attempt(lambda: str(with_handler(0, fail)))
    print(exits_by(0), closed())
    try:
        with_handler(0, lambda text: through(text))  # noqa: PLW0108
    except Failure as e:
        print("lambda", e)
    for code in range(1, 3):
        try:
            usage(code)
        except SystemExit as e:
            print("exit", e)


if __name__ == "__main__":
    main()
