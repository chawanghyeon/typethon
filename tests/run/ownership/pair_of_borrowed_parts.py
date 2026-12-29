from dataclasses import dataclass, field

from typethon import borrow


@dataclass
class Event:
    name: str
    parts: dict[str, "Event"] = field(default_factory=dict)
    marks: list[int] = field(default_factory=list)

    def _child(self, name: str) -> borrow["Event"]:
        return self.parts[name]


def ends(events: list[Event], i: int) -> str:
    first, last = events[0], events[-1]
    a, b = events[i], events[i - 1]
    return first.name + last.name + a.name + b.name + str(len(a.marks))


def both(old: Event, new: Event, name: str) -> bool:
    left, right = old._child(name), new._child(name)
    x, y = old.parts[name], new.parts[name]
    return left.marks == right.marks and x.name == y.name


def found(old: Event, new: Event, name: str) -> str:
    first, second = old.parts.get(name), new.parts.get("no")
    if first is not None and second is None:
        return first.name
    return "-"


def main() -> None:
    events = [Event("a"), Event("b"), Event("c")]
    print(ends(events, 1))
    one, two = Event("r", {"k": Event("z", marks=[1])}), Event("s", {"k": Event("z", marks=[1])})
    print(both(one, two, "k"), found(one, two, "k"))
    rows = [[1, 2], [3], [4, 5]]
    low, high = rows[0], rows[-1]
    print(low, high, sum(low) + sum(high))
    for i in range(1, 3):
        before, now = rows[i - 1], rows[i]
        print(len(before), len(now))


if __name__ == "__main__":
    main()
