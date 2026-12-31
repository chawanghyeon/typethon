from collections.abc import Iterator

NAME: str | int = "slow"


class Probe:
    def __init__(self, heat: int) -> None:
        self.heat: int = heat

    @property
    def reading(self) -> int:
        global NAME
        NAME = 7
        return self.heat

    def __str__(self) -> str:
        global NAME
        NAME = 7
        return "probe"


def marks() -> Iterator[int]:
    global NAME
    yield 1
    NAME = 7
    yield 2


def main() -> None:
    probe = Probe(3)
    if isinstance(NAME, str):
        print(probe.reading)
        print(NAME.upper())
    if isinstance(NAME, str):
        print(probe)
        print(NAME.upper())
    it = marks()
    if isinstance(NAME, str):
        print(list(it))
        print(NAME.upper())


if __name__ == "__main__":
    main()
