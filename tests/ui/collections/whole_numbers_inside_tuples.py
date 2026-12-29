RATES = [("a", 1, 0.5), ("b", 2, 1), ("c", 3, 2.5)]


def price(kilos: float) -> float:
    for limit, cost in [(2, 4.99), (5, 7.5), (31.5, 16.49)]:
        if kilos <= limit:
            return cost
    return 0.0


def main() -> None:
    print(price(3.0), price(1.0), price(30.0))
    for name, n, rate in RATES:
        print(name, n, f"{rate:.2f}", rate * 2.5)


if __name__ == "__main__":
    main()
