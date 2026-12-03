def collatz(n: int) -> int:
    steps = 0
    while n != 1:
        n = n // 2 if n % 2 == 0 else 3 * n + 1
        steps += 1
    return steps


def first_negative(xs: list[int]) -> int:
    i = 0
    while i < len(xs) and xs[i] >= 0:
        i += 1
    return i


def main() -> None:
    print(collatz(27), first_negative([3, 1, 4]), first_negative([3, -1]))
    total = 0
    for i in range(10, 0, -3):
        if i == 4:
            continue
        total += i
    print(total)
    for i in range(3):
        for j in range(i, 5, 2):
            if j > 3:
                break
            print(i, j)
    found = False
    k = 0
    while True:
        k += 1
        if k * k > 50:
            found = True
            break
    print(found, k, not found or k > 100)
    print(-7 // 2, -7 % 2, 7 // -2, 7 % -2, abs(-5), min(3, 9), max(3, 9), int(2.9), int(-2.9), float(3))
    n = 9223372036854775807
    print(n, -n - 1)


if __name__ == "__main__":
    main()
