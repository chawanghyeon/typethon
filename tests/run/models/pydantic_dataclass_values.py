from dataclasses import field

from pydantic import ValidationError
from pydantic.dataclasses import dataclass


@dataclass
class Point:
    x: int
    y: int = 0
    tags: list[str] = field(default_factory=list)


def main() -> None:
    p = Point(1, 2)
    print(p)
    print(repr(Point(x=3)), p == Point(1, 2), p == Point(1, 3))
    q = Point(4, tags=["a"])
    q.tags.append("b")
    print(q.tags, Point(5).tags)
    try:
        print(Point(int("7")))
    except ValidationError as e:
        print(e)


if __name__ == "__main__":
    main()
