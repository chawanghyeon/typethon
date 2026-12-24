DAYS = ("Mon", "Tue", "Wed")
STEPS = (1, 0, -1)
MIXED = (1, "a")


class Walk:
    TURNS = (0, 1)

    def at(self, k: int) -> int:
        return self.TURNS[k]


def day(n: int) -> str:
    return DAYS[n % 3]


def main() -> None:
    pair = (3, 4)
    print(sum(pair), day(4), DAYS.index("Tue"), Walk().at(1))
    print([STEPS[k] for k in range(3)], len(STEPS), max(STEPS))
    for n in pair:
        print(n)
    a, b = pair
    print(a, b, DAYS[0], f"{DAYS[1]}")


if __name__ == "__main__":
    main()
