RATES = {"a": 2}
ROWS = [1, 2]


def rate(name: str):
    return RATES.get(name, 1)


def shout(name: str):
    print(name, RATES)


TOTALS = {name: rate(name) for name in ["a", "b"]}


def main() -> None:
    shout("x")
    print(TOTALS)


if __name__ == "__main__":
    main()
