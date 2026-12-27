import struct
from dataclasses import dataclass

ORDER = "<HH"
head = struct.Struct(ORDER)


@dataclass
class Box:
    size: int
    format: str


def packed(n: int) -> bytes:
    head = struct.Struct("<IH")
    return head.pack(n, 7)


def shown(head: Box) -> str:
    return f"{head.size} {head.format}"


def sizes(boxes: list[Box]) -> list[int]:
    return [head.size for head in boxes] + [head.size]


def longer(ORDER: str) -> str:
    return ORDER + ORDER


def main() -> None:
    print(packed(1), head.pack(1, 2), head.size, head.format)
    print(shown(Box(3, "round")), sizes([Box(5, "flat")]))
    print(longer("a"), struct.calcsize(ORDER))


if __name__ == "__main__":
    main()
