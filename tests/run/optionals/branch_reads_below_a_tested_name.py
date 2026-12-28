from dataclasses import dataclass


@dataclass
class Link:
    name: str
    sizes: list[int]
    after: "Link | None"


def grown(rows: list[Link], n: int) -> str:
    cur = rows[0]
    for i in range(n):
        inner = cur.after
        size = 0 if inner is None else inner.sizes[0]
        cur = Link(cur.name, [size, len(cur.sizes)], Link(cur.name + str(i), [i + 10], None))
    return f"{cur.name} {cur.sizes} {cur.after}"


def first(link: Link | None) -> int:
    return 0 if link is None else link.sizes[0]


def named(link: Link | None) -> str:
    text = "nothing" if link is None else "last" if link.after is None else link.after.name[0]
    return text


def shown(rows: list[Link]) -> list[int]:
    found: list[int] = []
    for row in rows:
        after = row.after
        size, name = (after.sizes[0] if after is not None else -1), row.name
        both = [0 if after is None else after.sizes[0], size]
        found = found + [n for n in both] + [len(name)]
    return found


def main() -> None:
    rows = [Link("one", [1, 2, 3], None), Link("two", [4], Link("three", [5, 6], None))]
    for n in range(4):
        print(grown(rows, n))
    print([first(row.after) for row in rows], [named(row) for row in rows], named(None))
    print(shown(rows), rows)


if __name__ == "__main__":
    main()
