from dataclasses import dataclass, field


@dataclass
class Item:
    name: str
    size: tuple
    tags: list
    marks: dict = field(default_factory=dict)
    seen: list = field(default_factory=list)
    near: list = None


def volume(item):
    a, b, c = item.size
    return a * b * c


def main():
    a = Item("printer", (45, 35, 30), ["x"])
    b = Item("card", (1, 2, 3), [])
    b.marks["k"] = 3
    b.seen.append("late")
    c = Item(name="c", size=(4, 5, 6), tags=[], near=[1.5])
    print(a, b, c, a.size[0] + b.size[1])
    print(sum(volume(i) for i in [a, b, c]))


if __name__ == "__main__":
    main()
