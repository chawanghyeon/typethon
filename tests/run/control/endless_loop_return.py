def first_square_above(n: int) -> int:
    k = 0
    while True:
        if k * k > n:
            return k * k
        k += 1


def spin() -> int:
    i = 0
    while True:
        i += 1
        if i == 10:
            break
    return i


def main() -> None:
    print(first_square_above(50), spin())


if __name__ == "__main__":
    main()
