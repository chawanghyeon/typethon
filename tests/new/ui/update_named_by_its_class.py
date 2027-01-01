from typethon import inout


class Tally:
    def __init__(self) -> None:
        self.n: int = 0

    def __iadd__(self: "inout[Tally]", k: int) -> Tally:
        self.n += k
        return self


def main() -> None:
    t = Tally()
    t += 2
    print(t.n)


if __name__ == "__main__":
    main()
