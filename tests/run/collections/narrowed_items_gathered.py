def gcd(*a: int | list[int]) -> int:
    found = [x for x in a if isinstance(x, int)]
    total = 0
    for x in found:
        left = x
        while left:
            total, left = left, total % left
    return total


def wholes(items: list[int | str]) -> tuple[list[int], list[int], dict[int, str]]:
    unique = {x for x in items if isinstance(x, int)}
    named: dict[int, str] = {x: "n" * x for x in items if isinstance(x, int)}
    return [x + 1 for x in items if isinstance(x, int)], sorted(unique), named


def texts(items: list[int | str]) -> list[str]:
    out: list[str] = []
    for x in items:
        if isinstance(x, str):
            out.append(x)
    return out


def given(items: list[int | None]) -> list[int]:
    return [x for x in items if x is not None]


def sizes(items: list[int | list[int]]) -> list[int]:
    return [len(x) for x in items if isinstance(x, list)]


def rows(items: list[int | list[int]]) -> list[list[int]]:
    return [x.copy() for x in items if isinstance(x, list)]


def longest(items: list[int | list[int]]) -> int:
    lists = [x for x in items if isinstance(x, list)]
    return max(len(x) for x in lists) + sum(lists[0])


def main() -> None:
    print(gcd(12, [5], 18), gcd([1], 7))
    mixed: list[int | str] = [3, "a", 1, "long text that is not short", 3]
    print(wholes(mixed), texts(mixed), given([1, None, 3]))
    nested: list[int | list[int]] = [1, [2, 3], [4]]
    print(sizes(nested), rows(nested), longest(nested), nested)


if __name__ == "__main__":
    main()
