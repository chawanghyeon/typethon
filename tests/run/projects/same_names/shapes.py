from dataclasses import dataclass

LIMIT = 20


@dataclass
class Box:
    label: str


def area(box: Box) -> int:
    return len(box.label)
