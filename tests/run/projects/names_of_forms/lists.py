from dataclasses import dataclass


@dataclass
class Field:
    name: str


def unique(items: list[str]) -> list[str]:
    found: list[str] = []
    for item in items:
        if item not in found:
            found.append(item)
    return found


def auto(count: int) -> list[int]:
    return [n + 1 for n in range(count)]


def field(name: str) -> Field:
    return Field(name)
