from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Item:
    name: str
    qty: int


@dataclass
class Config:
    depth: int = 3


def pick(names: dict[str, list[str]], key: str) -> int:
    found = names[key] if key in names else []
    return len(found)


def first(items: list[Item]) -> str:
    best = items[0] if items else Item("none", 0)
    return f"{best.name}:{best.qty}"


def configured(given: Config | None) -> int:
    config = given if given is not None else Config()
    return config.depth


def load(key: str) -> list[int]:
    print("load", key)
    return [len(key)]


def cached(cache: dict[str, list[int]], key: str) -> list[int]:
    row = cache.get(key) or load(key)
    return [*row, 0]


def nested(a: list[int], b: list[int], flag: int) -> int:
    chosen = a if flag == 1 else (b if flag == 2 else [])
    return len(chosen)


def main() -> None:
    names = {"x": ["a", "b"]}
    for key in ("x", "y", "x"):
        print(key, pick(names, key))
    print(first([Item("pen", 2)]), first([]))
    print(configured(Config(7)), configured(None))
    cache = {"ab": [1, 2]}
    print(cached(cache, "ab"), cached(cache, "abc"))
    print(nested([1], [2, 3], 1), nested([1], [2, 3], 2), nested([1], [2, 3], 3))
    stored = [[1], [2]]
    for i in range(3):
        found = stored[i] if i < len(stored) else []
        found.append(9)
        print(i, found)
    print(stored)
    total = 0
    left = [1, 2]
    right = [3]
    for flag in (True, False):
        for n in left if flag else right:
            total += n
    print(total)
    print([n * 2 for n in (left if total > 3 else [])])
    print(f"{left if total else []}")


if __name__ == "__main__":
    main()
