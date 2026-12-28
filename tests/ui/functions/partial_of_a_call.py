from functools import partial


def measured(log: list[str]) -> int:
    print("measured", len(log))
    return len(log) + 2


def main() -> None:
    log = ["a"]
    floor = 1
    best = partial(max, floor, measured(log))

    def shown(floor: int) -> str:
        return str(best(floor))

    print("made")
    print(shown(2), shown(9))
    print(best(4))


if __name__ == "__main__":
    main()
