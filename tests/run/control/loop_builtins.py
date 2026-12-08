def counted(names: list[str]) -> None:
    for i, name in enumerate(names, 1):
        print(i, name)
    for i, ch in enumerate("héllo"):
        print(i, ch)
    for i, ch in enumerate("ab", start=10):
        print(i, ch)


def zipped(names: list[str], ages: list[int]) -> None:
    for name, age in zip(names, ages, strict=False):
        print(name, age)
    for a, b, c in zip(ages, names, ["x", "y", "z", "w"], strict=False):
        print(a, b, c)
    sums = [a + b for a, b in zip(ages, sorted(ages), strict=False)]
    print(sums)


def backwards(names: list[str], ages: list[int]) -> None:
    for name in reversed(names):
        print(name)
    for k in reversed(range(1, 10, 3)):
        print(k)
    for k in reversed(range(4)):
        print(k)
    total = 0
    for age in reversed(ages):
        if age > 40:
            continue
        total += age
    print(total)
    pairs = [(1, "a"), (2, "b")]
    for n, s in reversed(pairs):
        print(n, s)
    doubled = [a * 2 for a in reversed(ages)]
    print(doubled)


def main() -> None:
    names = ["ann", "bob", "cy"]
    ages = [31, 42, 27, 99]
    counted(names)
    zipped(names, ages)
    backwards(names, ages)


if __name__ == "__main__":
    main()
