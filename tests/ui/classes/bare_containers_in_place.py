from dataclasses import dataclass, field


@dataclass
class Seen:
    names: set = field(default_factory=set)
    rows: list = field(default_factory=list)

    def add(self, name: str) -> None:
        self.names.add(name)
        self.rows.append(len(name))


class Box:
    def __init__(self) -> None:
        self.items: list = []
        self.index: dict = {}

    def put(self, k: str, v: float) -> None:
        self.items.append(v)
        self.index[k] = v


def main() -> None:
    groups: dict[str, set] = {}
    seen: set = set()
    seen.add(3)
    out: list = []
    out.append("a")
    groups.setdefault("a", set()).add(1)
    print(groups, seen, out)
    s = Seen()
    s.add("x")
    print(s)
    b = Box()
    b.put("a", 1.0)
    print(b.items)


if __name__ == "__main__":
    main()
