import subprocess
from collections.abc import Callable
from dataclasses import dataclass


@dataclass
class Kept:
    seen: list


def stats(n: int) -> dict:
    return {"n": n, "name": "a"}


def found(n: int) -> dict:
    if n == 0:
        return None
    return {"n": n, "ok": True}


def names(xs: list) -> list:
    return [x.upper() for x in xs]


def pick(used: set, n: int) -> int:
    used.add(n)
    return len(used)


def rows(table: list[dict]) -> int:
    return sum(len(row) for row in table)


def last(xs: list = None) -> int:
    return xs[-1] if xs else 0


def run(f: Callable, n: int) -> int:
    return f(n)


def pair() -> tuple:
    return 1, "a"


def wrong(xs: list) -> int:
    return len(xs)


def unknown(xs: dict) -> None:
    print("nothing calls this")


def order(groups: dict[str, dict[str, int]]) -> None:
    for name, group in sorted(groups.items()):
        print(name, len(group))


def echo(command: tuple[str, ...]) -> None:
    print(subprocess.run(command, capture_output=True, text=True).stdout)


def main() -> None:
    print(stats(3)["n"], found(0), names(["a"]), pick({1}, 4), run(lambda x: x + 1, 3), pair())
    print(rows([{"a": 1}]), last(), last([2]), wrong("abc"))
    order({"b": {"x": 1}, "a": {}})
    echo(("echo", "hi"))


if __name__ == "__main__":
    main()
