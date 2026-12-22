PRICES = {"apple": 3, "pear": 5, "plum": 2}
NAMES = ["apple", "pear", "plum"]


def cheapest() -> str:
    return min(NAMES, key=lambda n: PRICES[n])


def priciest() -> str:
    return max(NAMES, key=lambda n: PRICES[n])


def main() -> None:
    print(cheapest(), priciest())


if __name__ == "__main__":
    main()
