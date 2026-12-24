from dataclasses import dataclass


@dataclass
class Issue:
    id: str

    def shown(self) -> str:
        return "issue " + self.id


@dataclass
class Detail(Issue):
    blocks: list[str]

    def shown(self) -> str:
        return "detail " + self.id


@dataclass
class Listing:
    items: list[Issue]


def shown(items: list[Issue]) -> list[str]:
    return [item.shown() for item in items]


def main() -> None:
    items = [Issue(str(i)) for i in range(2)]
    items.append(Detail("one", []))
    print(shown(items), len(Listing(items).items))
    print(shown([Issue("a"), Detail("b", ["c"])]))
    grown = []
    for name in ("x", "y"):
        grown.append(Issue(name))
    print(shown(grown))
    table = {name: Issue(name) for name in ("p", "q")}
    table["r"] = Detail("r", [])
    print([item.shown() for item in table.values()])
    named = {}
    named["k"] = Issue("k")
    named["l"] = Detail("l", [])
    print([item.shown() for item in named.values()])


if __name__ == "__main__":
    main()
