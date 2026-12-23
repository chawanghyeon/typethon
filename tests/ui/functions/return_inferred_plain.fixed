def words(text: str) -> list[str]:
    return text.split()


def lengths(text: str) -> dict[str, int]:
    return {w: len(w) for w in words(text)}


def longest(text: str) -> str:
    best = ""
    for w in words(text):
        if len(w) > len(best):
            best = w
    return best


def pairs(n: int) -> list[tuple[int, str]]:
    return [(i, str(i)) for i in range(n)]


def first_or_none(xs: list[int]) -> int | None:
    if xs:
        return xs[0]
    return None


def banner(title: str) -> None:
    line = "-" * len(title)
    print(line)
    print(title)
    print(line)


def collatz(n: int) -> int:
    if n == 1:
        return 0
    if n % 2 == 0:
        return 1 + collatz(n // 2)
    return 1 + collatz(3 * n + 1)


def main() -> None:
    banner("inferred")
    print(words("a bb ccc"))
    print(lengths("a bb ccc"))
    print(longest("a bb ccc"))
    print(pairs(3))
    print(first_or_none([]), first_or_none([4]))
    print(collatz(6))


if __name__ == "__main__":
    main()
