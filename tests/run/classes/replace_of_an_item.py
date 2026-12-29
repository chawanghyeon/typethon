from dataclasses import dataclass, field, replace


@dataclass
class Cue:
    at: int
    text: str = "x"
    lines: list[str] = field(default_factory=list)


@dataclass
class Track:
    cues: list[Cue]
    by: dict[str, Cue]


def told(n: int) -> int:
    print("told", n)
    return n


def main() -> None:
    t = Track([Cue(1), Cue(2, "b", ["q"])], {"k": Cue(3)})
    i = 1
    print(replace(t.cues[0], lines=[]), replace(t.cues[-1], at=5, lines=["n"]), replace(t.by["k"], lines=[], at=i + 1))
    print(replace(t.cues[i], text=t.cues[0].text, lines=t.cues[1].lines.copy()))
    try:
        print(replace(t.cues[7], at=told(4), lines=[]))
    except IndexError as e:
        print(e)


if __name__ == "__main__":
    main()
