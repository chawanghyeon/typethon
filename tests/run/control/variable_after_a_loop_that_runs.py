UNITS = ("B", "KiB", "MiB")


def human(size: int) -> str:
    value = float(size)
    for unit in UNITS:
        if value < 1024 or unit == "MiB":
            break
        value /= 1024
    return f"{value:.1f} {unit}"


def last(n: int) -> int:
    for i in range(3):
        if i == n:
            continue
        break
    return i


def pairs() -> str:
    for a, b in [("x", 1), ("y", 2)]:
        print(a, b)
    for c in "abc":
        print(c)
    return f"{a} {b} {c}"


def main() -> None:
    print(human(10), human(5000), human(10**9))
    print(last(0), last(1))
    print(pairs())
    for word in ("only",):
        kept = word.upper()
    print(word, kept)
    for n in range(2, 8, 3):
        print(n)
    print("done", n)


if __name__ == "__main__":
    main()
