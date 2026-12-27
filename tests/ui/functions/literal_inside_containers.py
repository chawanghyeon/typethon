from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

Mode = Literal["fast", "slow"]


@dataclass
class Job:
    mode: Mode = "fast"


def run(modes: list[Mode]) -> int:
    return len(modes)


def maybe(modes: dict[str, list[Mode]] | None) -> int:
    return 0 if modes is None else len(modes)


def each(act: Callable[[str], None]) -> None:
    act("other")


def show(mode: Mode) -> None:
    print(mode)


def grown(mode: Mode) -> str:
    kept: Mode = mode
    kept += "er"
    return kept


def unpacked(pair: tuple[str, int]) -> str:
    kept: Mode = "fast"
    kept, count = pair
    return f"{kept}{count}"


def stored(job: Job, pair: tuple[str, int]) -> Job:
    made = Job(job.mode)
    made.mode, count = pair
    print(count)
    return made


def main() -> None:
    words = "fast other".split()
    print(run(words))
    print(maybe({"a": words}))
    each(show)
    modes: set[Mode] = {"fast"}
    modes.update(words)
    listed: list[Mode] = ["fast", *words]
    print(modes, listed, grown("slow"), unpacked(("other", 1)), stored(Job(), ("other", 1)))


if __name__ == "__main__":
    main()
