from __future__ import annotations

from collections.abc import Iterator

from typethon import inout


class Log:
    def __init__(self) -> None:
        self.lines: list[str] = []

    def add(self: inout[Log], line: str) -> None:
        self.lines.append(line)


def divide(a: int, b: int) -> int:
    try:
        return a // b
    except ZeroDivisionError:
        print("zero")
        return -1
    finally:
        print("done", a, b)


def loop(xs: list[int]) -> int:
    total = 0
    for x in xs:
        try:
            if x == 0:
                continue
            if x > 5:
                break
            total += x
        finally:
            print("saw", x)
    return total


def nested(n: int) -> str:
    text = "start"
    try:
        try:
            if n == 1:
                raise ValueError("one")
            if n == 2:
                raise KeyError("two")
            text += " fine"
        except ValueError as e:
            text += f" caught {e}"
        else:
            text += " else"
        finally:
            text += " inner"
            print("inner", n)
    finally:
        print("outer", n)
    return text


def numbers(limit: int) -> Iterator[int]:
    n = 0
    try:
        while n < limit:
            yield n
            n += 1
    finally:
        print("closed at", n)


def raises() -> None:
    items = [1, 2, 3]
    try:
        items.append(4)
        print(items[9])
    finally:
        items.append(5)
        print(items)


def main() -> None:
    print(divide(7, 2), divide(1, 0))
    print(loop([1, 0, 2, 9, 4]))
    print(nested(0))
    print(nested(1))
    try:
        print(nested(2))
    except KeyError as e:
        print("outside", e)
    print(list(numbers(3)))
    for n in numbers(5):
        if n == 1:
            break
        print(n)
    try:
        raises()
    except IndexError as e:
        print("index", e)
    log = Log()
    try:
        log.add("a")
    finally:
        log.add("b")
    print(log.lines)


if __name__ == "__main__":
    main()
