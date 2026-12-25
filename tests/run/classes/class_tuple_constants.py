class Stats:
    good, bad = 0, 0
    names = ["a"]

    def show(self) -> str:
        return f"{Stats.good} {self.bad}"


def main() -> None:
    Stats.good += 1
    print(Stats().show())


if __name__ == "__main__":
    main()
