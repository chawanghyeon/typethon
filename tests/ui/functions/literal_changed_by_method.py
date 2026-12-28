from collections.abc import Iterator
from typing import Literal

Mode = Literal["slow", "off", "fast"]

MODE: Mode = "slow"


class Probe:
    def __init__(self, heat: int) -> None:
        self.heat: int = heat

    @property
    def reading(self) -> int:
        global MODE
        MODE = "fast"
        return self.heat

    def __add__(self, more: int) -> int:
        global MODE
        MODE = "fast"
        return self.heat + more

    def __bool__(self) -> bool:
        global MODE
        MODE = "fast"
        return self.heat > 0

    def __str__(self) -> str:
        global MODE
        MODE = "fast"
        return f"probe {self.heat}"


def marks() -> Iterator[int]:
    global MODE
    yield 1
    MODE = "fast"
    yield 2


def reset() -> None:
    global MODE
    MODE = "slow"


def by_getter(probe: Probe) -> None:
    if MODE != "fast":
        print("reading", probe.reading)
        match MODE:
            case "slow":
                print("slow")
            case "off":
                print("off")


def by_operator(probe: Probe) -> None:
    if MODE != "fast":
        print("total", probe + 4)
        match MODE:
            case "slow":
                print("slow")
            case "off":
                print("off")


def by_truth(probe: Probe) -> None:
    if MODE != "fast" and probe:
        match MODE:
            case "slow":
                print("slow")
            case "off":
                print("off")


def by_text(probe: Probe) -> None:
    if MODE != "fast":
        print(probe)
        match MODE:
            case "slow":
                print("slow")
            case "off":
                print("off")


def by_loop() -> None:
    it = marks()
    if MODE != "fast":
        for n in it:
            print(n)
        match MODE:
            case "slow":
                print("slow")
            case "off":
                print("off")


def by_list() -> None:
    it = marks()
    if MODE != "fast":
        print(list(it))
        match MODE:
            case "slow":
                print("slow")
            case "off":
                print("off")


def in_loop(probe: Probe) -> None:
    if MODE != "fast":
        for n in range(2):
            match MODE:
                case "slow":
                    print("slow", n)
                case "off":
                    print("off", n)
            print("reading", probe.reading)


def main() -> None:
    probe = Probe(3)
    by_getter(probe)
    reset()
    by_operator(probe)
    reset()
    by_truth(probe)
    reset()
    by_text(probe)
    reset()
    by_loop()
    reset()
    by_list()
    reset()
    in_loop(probe)


if __name__ == "__main__":
    main()
