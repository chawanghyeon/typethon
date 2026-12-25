from dataclasses import dataclass
from typing import Any


@dataclass
class Msg:
    n: int


@dataclass
class Sub(Msg):
    pass


def shown(
    x: Any,  # noqa: ANN401
    y: int | str,
    z: Msg | None,
    m: Msg,
) -> None:
    print(type(x), type(y), type(z), type(m))
    print(f"{type(x)!r} {type(y)}", str(type(m)))
    print(f"bad {type(x)} and {type(m)!r}")


def main() -> None:
    shown({}, 1, None, Msg(1))
    shown([None], "a", Msg(2), Sub(1))
    shown(None, 3, Msg(2), Sub(1))
    try:
        raise ValueError("a")
    except ValueError as e:
        print(type(e).__name__)


if __name__ == "__main__":
    main()
