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


def main() -> None:
    powers_of_two()
    scaled_randoms()


if __name__ == "__main__":
    main()
