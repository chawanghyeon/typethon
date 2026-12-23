from dataclasses import dataclass, field

from typethon import borrow


@dataclass
class Item:
    name: str


@dataclass
class Box:
    items: list[Item] = field(default_factory=list)

    @property
    def top(self) -> borrow[Item]:
        return self.items[0]

    @property
    def many(self) -> borrow[list[Item]]:
        return self.items

    def __getitem__(self, i: int) -> borrow[Item]:
        return self.items[i]

    def __len__(self) -> int:
        return len(self.items)


def main() -> None:
    box = Box([Item("a")])
    print(box.top.name, box.top, len(box.many))
    t = box.top
    print(t.name)
    for i in box.many:
        print(i)
    box.top.name = "z"
    box[0].name += "y"
    box.many.append(Item("b"))
    second = box[1]
    second.name = "c"
    print(box, box[0], box[1].name, len(box))


if __name__ == "__main__":
    main()
