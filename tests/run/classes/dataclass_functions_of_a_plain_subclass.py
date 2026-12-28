from dataclasses import asdict, astuple, dataclass, fields, is_dataclass, replace


@dataclass
class Point:
    x: int
    y: int = 0


class Named(Point):
    def label(self) -> str:
        return f"<{self.x}|{self.y}>"


class Last(Named):
    pass


@dataclass
class Line:
    start: Last
    width: int


@dataclass(frozen=True)
class Tag:
    text: str


class Loud(Tag):
    def parts(self) -> str:
        return f"{astuple(self)} {[f.name for f in fields(self)]}"


def main() -> None:
    named = Named(3, 4)
    print(is_dataclass(named), is_dataclass(Named))
    print(asdict(named), astuple(named))
    print([f.name for f in fields(named)], [f.name for f in fields(Last)])
    moved = replace(named, x=9)
    print(moved, moved.label(), type(moved).__name__)
    print(asdict(Line(Last(3, 4), 2)), astuple(Last(5)))
    print(Loud("a").parts())


if __name__ == "__main__":
    main()
