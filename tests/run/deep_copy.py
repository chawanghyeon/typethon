from dataclasses import dataclass


@dataclass
class Box:
    tag: str
    rows: list[list[int]]


def main() -> None:
    a = Box("a", [[1], [2]])
    b = a.copy()
    b.rows[0].append(9)
    b.tag += "!"
    s = b.tag.copy()
    print(a.rows, a.tag, b.rows, b.tag, s)
