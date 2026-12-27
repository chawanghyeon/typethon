from collections.abc import Callable
from typing import Literal

Mode = Literal["fast", "slow"]


def shown(texts: list[str]) -> str:
    return "+".join(texts)


def run(modes: list[Mode]) -> int:
    return len(modes)


def joined(modes: list[Mode], words: list[str]) -> list[str]:
    return modes + words


def each(act: Callable[[Mode], None]) -> None:
    act("slow")


def show(text: str) -> None:
    print("text", text)


def swapped(one: Mode, other: Mode) -> str:
    first: Mode = one
    second: Mode = other
    if first == "fast":
        first, second = second, first
    return f"{first} {second}"


def parsed() -> int:
    return 3


def main() -> None:
    modes: list[Mode] = ["fast", "slow"]
    print(shown(modes), run(modes[1:]), run(["fast"] + modes), run([*modes, "slow"]))  # type: ignore  # noqa: RUF005
    print(shown(joined(modes, ["x"])), shown(modes + "y z".split()))  # type: ignore
    words = {"fast", "other"}
    known: set[Mode] = {"fast", "slow"}
    print(known & words, known - words, known.intersection(words))
    print(len(known | words), len(known.union(words)), len(known.symmetric_difference(words)))
    print(swapped("fast", "slow"), swapped("slow", "fast"))
    known -= words
    known.update(["slow"])
    print(known)
    mode: Mode = "fast"
    mode, count = "slow", parsed()
    print(mode, count)
    each(show)


if __name__ == "__main__":
    main()
