import copy
from collections.abc import Iterable, Iterator
from typing import Any


def report(lines: Iterable[str]) -> int:
    return sum(len(m) for m in lines)


def gen(lines: Iterable[str]) -> Iterator[str]:
    for x in lines:
        yield x + "!"


def outer(lines: Iterable[str]) -> int:
    return report(lines)


def outer2(lines: Iterable[str]) -> list[str]:
    return list(gen(lines))


def outer3(lines: Iterable[str]) -> list[str]:
    a = gen(lines)
    return [x for x in a]


def keyed(rows: list[dict[str, Any]]) -> dict[str, Any]:
    return {str(r["name"]): copy.deepcopy(r) for r in rows}


def listed(rows: list[dict[str, Any]]) -> list[Any]:
    return [copy.deepcopy(r) for r in rows]


def main() -> None:
    print(outer(["x", "yy"]), outer2(["x", "yy"]), outer3(("a", "b")))
    rows: list[dict[str, Any]] = [{"name": "n", "v": 1}]
    print(keyed(rows), listed(rows))


if __name__ == "__main__":
    main()
