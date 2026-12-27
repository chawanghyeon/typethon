from dataclasses import dataclass

limit = 5
label = "conf"


@dataclass
class Size:
    n: int


@dataclass
class Conf:
    limit: int = limit
    label: str = label

    def scaled(self, by: int = 2) -> int:
        return self.limit * by

    def size(self) -> Size:
        return Size(self.limit)


@dataclass
class Box:
    Size: Size

    def grown(self) -> Size:
        return Size(self.Size.n + limit)


def shown() -> str:
    return f"{label} {limit}"
