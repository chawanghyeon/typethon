from dataclasses import dataclass

__all__ = ["Square", "unused"]


@dataclass
class Square:
    side: int

    def area(self) -> int:
        return self.side * self.side


def unused() -> int:
    return 0
