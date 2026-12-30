import copy
from dataclasses import dataclass, field
from datetime import UTC
from enum import Flag, auto
from typing import Self

from typethon import inout


class Need(Flag):
    NONE = 0
    PLUG = auto()
    AWAY = auto()
    BOTH = PLUG | AWAY


@dataclass(frozen=True)
class Box:
    name: str
    need: Need = Need.NONE
    others: tuple[Need, ...] = ()


@dataclass
class Yard:
    held: dict[Need, list[str]] = field(default_factory=dict)
    last: Need | None = None

    def put(self: inout[Self], box: Box) -> None:
        self.held.setdefault(box.need, []).append(box.name)
        self.last = box.need


def pick(boxes: list[Box], start: Need = Need.PLUG | Need.AWAY) -> Need:
    found = start
    for box in boxes:
        found = box.need
    return found


def main() -> None:
    need = Need.PLUG
    boxes = [Box("a", need), Box("b", need, (need, Need.BOTH)), Box("c")]
    print(boxes, pick(boxes), pick([]))
    yard = Yard()
    for box in boxes:
        yard.put(box)
    print(yard, yard.held[Need(1)], Need.AWAY in yard.held, yard.held.get(Need.AWAY, ["none"]))
    met = {box.need for box in boxes} | {Need.PLUG}
    print(len(met), Need.PLUG in met, Need.BOTH in met, (Need.PLUG, 2) in {(need, 2): "x"})
    joined = need
    joined |= Need.AWAY
    print(need, joined, copy.deepcopy(joined), joined == Need.BOTH, Box("a", need) == boxes[0])
    match boxes[1].need:
        case Need.AWAY:
            print("away")
        case other:
            print("other", other, UTC)


if __name__ == "__main__":
    main()
