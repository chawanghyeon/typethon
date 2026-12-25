from dataclasses import dataclass, field


@dataclass
class Group:
    items: list[str] = field(default_factory=list)


def names(rows: dict[str, list[str]], group: Group | None) -> str:
    raw = rows["first"]
    print(len(raw))
    raw = group.items if group is not None else []
    return ",".join(raw)


def longest(rows: dict[str, list[str]], keys: list[str]) -> int:
    best = rows["first"]
    for key in keys:
        best = rows[key] if key in rows else ["none", "at", "all"]
        print(best)
    return len(best)


def main() -> None:
    rows = {"first": ["a", "b"], "last": ["z"]}
    print(names(rows, Group(["x", "y"])))
    print(names(rows, None) == "")
    print(longest(rows, ["last", "lost"]), longest(rows, []))
    print(rows)


if __name__ == "__main__":
    main()
