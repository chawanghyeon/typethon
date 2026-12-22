from collections import defaultdict


class Pile:
    def __init__(self) -> None:
        self.n = 0


def main() -> None:
    d: defaultdict[str, Pile] = defaultdict(Pile)
    print(d["a"].n)


if __name__ == "__main__":
    main()
