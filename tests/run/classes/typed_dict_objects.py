from dataclasses import dataclass
from typing import NotRequired, TypedDict


@dataclass
class Studio:
    name: str
    budget: int


class Credit(TypedDict):
    studio: Studio
    scores: list[int]
    notes: NotRequired[list[str]]
    label: NotRequired[str]


def total(c: Credit) -> int:
    return sum(c["scores"])


def grow(c: Credit) -> Credit:
    return {"studio": Studio(c["studio"].name + "!", c["studio"].budget * 2), "scores": [*c["scores"], 0]}


def main() -> None:
    c: Credit = {"scores": [1, 2], "studio": Studio("Acme", 10)}
    print(c)
    c["studio"].budget += 5
    c["scores"].append(3)
    print(c["studio"].name, c["studio"].budget, total(c))
    c["notes"] = ["first"]
    if "notes" in c:
        c["notes"].append("second")
        print(len(c["notes"]))
    print(c)
    d = grow(c)
    print(d, total(d))
    if "label" not in c:
        c["label"] = "kept"
    print(c, "label" in c, "notes" in d)
    del c["notes"]
    print(c, len(c))
    print(c.pop("label"), len(c))
    items = [c, d]
    for x in items:
        print(x["studio"].name, len(x))


if __name__ == "__main__":
    main()
