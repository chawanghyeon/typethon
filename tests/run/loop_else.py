def first_multiple(xs: list[int], k: int) -> int:
    for x in xs:
        if x % k == 0:
            break
    else:
        return -1
    return x


def countdown(n: int) -> None:
    while n > 0:
        n -= 1
        if n == 7:
            print("seven")
            break
    else:
        print("lift off")


def main() -> None:
    print(first_multiple([3, 5, 10, 4], 5))
    print(first_multiple([3, 7], 5))
    countdown(3)
    countdown(9)
    for i in range(3):
        for j in range(3):
            if i == j == 1:
                break
        else:
            print("no break at", i)
            continue
        print("broke at", i)


if __name__ == "__main__":
    main()
