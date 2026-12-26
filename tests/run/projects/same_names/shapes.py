from dataclasses import dataclass
from typing import NewType

LIMIT = 20
Key = NewType("Key", str)


@dataclass
class Box:
    label: str


def area(box: Box) -> int:
    return len(box.label)
