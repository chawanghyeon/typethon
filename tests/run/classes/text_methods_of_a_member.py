from dataclasses import dataclass
from enum import Enum, IntEnum, StrEnum


class State(StrEnum):
    DRAFT = "draft"
    SENT = "sent-out"


class Kind(str, Enum):  # noqa: UP042
    BIG = "big"

    def upper(self) -> str:
        return "own"


class Level(IntEnum):
    LOW = 1


@dataclass
class Form:
    state: State
    kinds: list[Kind]


def shown(state: State) -> str:
    return state.title()


def main() -> None:
    s = State.SENT
    print(s.upper(), s.startswith("s"), s.endswith("z"), len(s), s + "x", s.replace("t", "T"))
    print(s.split("-"), s.partition("-"), State.DRAFT.join(["a", "b"]), s.encode(), s.center(12, "*"))
    f = Form(State.DRAFT, [Kind.BIG])
    print(f.state.upper(), f.kinds[0].upper(), f.kinds[0].capitalize(), f.kinds[0].find("g"), shown(f.state))
    print([k.zfill(5) for k in f.kinds], [m.count("t") for m in State], Level.LOW.bit_length(), len(State.DRAFT))
    for part in f.state.strip("d"):
        print(part)


if __name__ == "__main__":
    main()
