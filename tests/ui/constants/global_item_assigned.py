PRICES = {"a": 1}


def reprice(name: str) -> None:
    PRICES[name] = 2


def main() -> None:
    reprice("a")
    print(PRICES)


if __name__ == "__main__":
    main()
