from dataclasses import dataclass
from typing import Literal


@dataclass
class Job:
    name: str
    mode: Literal["fast", "slow"] = "fast"
    retries: Literal[0, 1, 3] = 0


def shout(mode: Literal["fast", "slow"]) -> str:
    return mode + "!"


def pick(slow: bool) -> Literal["fast", "slow"]:
    return "slow" if slow else "fast"


def rank(mode: Literal["fast", "slow"]) -> int:
    match mode:
        case "fast":
            return 1
        case "slow":
            return 2


def narrowed(mode: Literal["fast", "slow", "idle"]) -> str:
    if mode == "idle":
        return "nothing"
    only: Literal["fast", "slow"] = mode
    return only


def either(mode: Literal["fast", "slow", "idle"]) -> str:
    if mode == "fast" or mode == "slow":
        busy: Literal["fast", "slow"] = mode
        return busy
    return "free"


def maybe(mode: Literal["fast", "slow"] | None) -> str:
    if mode is None:
        return "none"
    return mode


def mixed(value: Literal["a", 1] | None) -> str:
    if value is None:
        return "none"
    if isinstance(value, int):
        return f"int {value}"
    return f"str {value}"


def main() -> None:
    job = Job("a", "slow", 3)
    print(job, shout(job.mode), shout("fast"))
    print(pick(True), pick(False), rank(pick(True)), rank("fast"))
    print(narrowed("idle"), narrowed("slow"), either("slow"), either("idle"), maybe(None), maybe("fast"))
    print(mixed("a"), mixed(1), mixed(None))
    modes: list[Literal["fast", "slow"]] = ["fast", "slow", "fast"]
    print(modes, len(modes), modes[0] == "fast")
    print(job.retries + 1, sorted(modes))
    label: str = pick(False)
    label = "anything"
    print(label)


if __name__ == "__main__":
    main()
