def longest(words: list[str]) -> str:
    return max(words, key=len, default="none")


def shortest(words: list[str]) -> str:
    return min(words, key=len, default="none")


def biggest(xs: list[int], fallback: int) -> int:
    return max(xs, key=lambda v: -v, default=fallback)


def main() -> None:
    print(longest(["a", "ccc", "bb"]))
    print(longest([]))
    print(shortest(["aa", "b", "ccc"]))
    print(shortest([]))
    print(biggest([3, 1, 2], 0))
    print(biggest([], -7))


if __name__ == "__main__":
    main()
