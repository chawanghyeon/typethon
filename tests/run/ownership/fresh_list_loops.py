from dataclasses import dataclass


@dataclass
class Item:
    name: str
    tags: list[str]


def make(names: list[str]) -> list[Item]:
    return [Item(n, [n, n.upper()]) for n in names]


def index_by_name() -> dict[str, Item]:
    return {i.name: i for i in [Item("a", ["x"]), Item("b", [])]}


def collect(names: list[str]) -> list[Item]:
    return [i for i in make(names)]


def firsts(names: list[str]) -> list[str]:
    out: list[str] = []
    for item in make(names):
        out.append(item.name)
        if item.name == "stop":
            break
    return out


def bumped() -> list[int]:
    sizes: list[int] = []
    for item in [Item("a", []), Item("b", ["t"])]:
        item.tags.append("new")
        sizes.append(len(item.tags))
    return sizes


def risky(limit: int) -> int:
    total = 0
    try:
        for item in make(["a", "b", "c"]):
            if len(item.tags) > limit:
                raise ValueError(item.name)
            total += 1
    except ValueError as e:
        return -len(str(e))
    return total


def pairs() -> list[str]:
    out: list[str] = []
    for a in [Item("p", ["1"]), Item("q", ["2"])]:
        for b in [Item("r", []), Item("s", [])]:
            out.append(a.name + b.name)
    return out


def regroup(names: list[str]) -> dict[str, list[str]]:
    table: dict[str, list[str]] = {}
    for item in make(names):
        table[item.name] = item.tags.copy()
    return table


def keep_tagged(names: list[str]) -> list[Item]:
    return [i for i in make(names) if len(i.name) > 1]


def main() -> None:
    print(keep_tagged(["a", "bb", "ccc"]))
    print(index_by_name())
    print(collect(["a", "b"]))
    print(firsts(["a", "stop", "c"]), firsts([]))
    print(bumped())
    print(risky(5), risky(1))
    print(pairs())
    print(regroup(["m", "n"]))
    copied = list(make(["k"]))
    copied[0].tags.append("z")
    print(copied)


if __name__ == "__main__":
    main()
