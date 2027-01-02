import json
from dataclasses import dataclass


class Money:
    def __init__(self, cents: int) -> None:
        self.cents: int = cents


@dataclass
class User:
    name: str
    tags: list[str]
    extra: dict[str, int]

    def told(self) -> str:
        return json.dumps({"name": self.name, "tags": self.tags, "extra": self.extra, "count": len(self.tags)})


def made(n: int) -> list[int]:
    return [n]


ROWS = [1, 2]


def objects() -> None:
    users = [User("a", ["x"], {"k": 1}), User("b", [], {})]
    print([u.told() for u in users])
    print(json.dumps([{"name": u.name, "tags": u.tags} for u in users]))
    print(json.dumps({"n": 1, "rows": [x for x in (made(1), made(2))], "all": ROWS}), ROWS)
    table = {"a": [1]}
    print(json.dumps({"a": table["a"], "b": "x", "c": table.get("z"), "d": sorted(table)}), table)
    for u in users:
        row = json.dumps({"u": u.tags, "ok": bool(u.tags)}, indent=2)
        u.tags.append("z")
        print(row)
    print(users)


def displays() -> None:
    tags = ["a", "b"]
    print(json.dumps({"tags": tags, "n": 1, "more": {"x": 1.5, "y": [None, [], {}]}, "none": None}), tags)
    print(json.dumps([1, "two", {"three": 3.5}, (1, 2), []], indent=1))
    print(json.dumps({"price": Money(5), "rows": [Money(1), 2]}, default=lambda m: m.cents))
    print(json.dumps({"ok": True, "items": [{"id": n, "tags": tags} for n in range(2)]}))


def used_again() -> None:
    tags = ["a", "b"]
    print(json.dumps({"tags": tags, "n": 1}), tags)
    print(json.dumps({"tags": tags, "n": ["c"]}), tags)
    print(json.dumps([{"tags": tags} for n in range(2)]), tags)
    print(json.dumps([{"id": n, "tags": tags} for n in range(2)]), tags)
    print(json.dumps({"ok": {"tags": tags}}), tags)


def main() -> None:
    objects()
    displays()
    used_again()


if __name__ == "__main__":
    main()
