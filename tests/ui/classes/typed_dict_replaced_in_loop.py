from typing import NotRequired, TypedDict

from typethon import inout


class Inner(TypedDict):
    y: int
    x: NotRequired[str]


class Outer(TypedDict):
    inner: Inner
    name: str


def read(m: inout[Outer]) -> list[str]:
    out: list[str] = []
    if "x" in m["inner"]:
        for i in range(3):
            try:
                out.append(m["inner"]["x"] + str(i))
            except KeyError as e:
                out.append(f"missing {e}")
            m["inner"] = {"y": i}
    return out


def main() -> None:
    outer: Outer = {"inner": {"y": 0, "x": "a text of some length to be freed"}, "name": "n"}
    print(read(outer))
    print(read(outer), outer)


if __name__ == "__main__":
    main()
