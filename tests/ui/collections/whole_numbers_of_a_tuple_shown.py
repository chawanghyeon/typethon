def price(kilos: int) -> float:
    for limit, cost in [(2, 4.99), (5, 7)]:
        if kilos <= limit:
            return cost
    return 0.0


def main() -> None:
    print(price(3))
    for name, share in [("a", 1), ("b", 0.5)]:
        print(name, share)
    rows = [(1, 0.5), (2, 3)]
    print(rows)


if __name__ == "__main__":
    main()
