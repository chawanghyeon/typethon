from dataclasses import dataclass, field


@dataclass
class R:
    day: int
    text: str = "t"


@dataclass
class Tank:
    readings: list[R]
    rows: list[list[int]] = field(default_factory=list)

    def ends(self) -> str:
        first, last = min(self.readings, key=lambda r: r.day), max(self.readings, key=lambda r: r.day)
        return f"{first.day}-{last.day} {first.text}{last.text}"

    def half(self) -> list[int]:
        last, half = self.rows[-1], 2 ** (len(self.rows) - 1)
        return [n + half for n in last]


def told(xs: list[R]) -> int:
    print("told", len(xs))
    return xs[1].day


def main() -> None:
    t = Tank([R(3), R(1), R(9, "z")], [[1, 2], [3]])
    print(t.ends(), t.half())
    a, b, c = t.readings[0], told(t.readings), t.readings[-1]
    print(a, b, c)
    for i in range(4):
        try:
            x, y = t.readings[i], told(t.readings[i:])
            print(x.day, y)
        except IndexError as e:
            print(e)


if __name__ == "__main__":
    main()
