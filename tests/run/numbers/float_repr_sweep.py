def powers_of_two() -> None:
    x = 1.0
    for _ in range(1074):
        x = x / 2.0
    for k in range(2098):
        print(k, x, -x, x * 3.0, x * 5.0)
        x = x * 2.0


def scaled_randoms() -> None:
    state = 12345
    for i in range(3000):
        state = (state * 1103515245 + 12345) % 2147483648
        high = state
        state = (state * 1103515245 + 12345) % 2147483648
        x = float(high) * 4194304.0 + float(state % 4194304)
        for _ in range(i % 120):
            x = x / 2.0
        for _ in range(i % 7 * 10):
            x = x * 2.0
        print(x, x / 1e300, x * 1e290, x / 7.0)


def edges() -> None:
    for x in [1.7976931348623157e308, 1.7976931348623155e308, 2.2250738585072014e-308, 2.225073858507201e-308]:
        print(x, x * (1.0 - 2.220446049250313e-16), x * (1.0 + 2.220446049250313e-16), x / 3.0, x * 0.1)
    small = 1.0
    large = 2.0 / 3.0
    for k in range(1, 40):
        small = small / 10.0
        large = large * 10.0
        print(1.0 / k, small, large)


def main() -> None:
    powers_of_two()
    scaled_randoms()
    edges()


if __name__ == "__main__":
    main()
