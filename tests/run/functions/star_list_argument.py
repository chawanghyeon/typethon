def join_all(sep: str, *parts: str) -> str:
    return sep.join(parts)


def total(*nums: int) -> int:
    return sum(nums)


def main() -> None:
    words = ["a", "b", "c"]
    print(join_all("-", *words))
    print(words)
    nums = [1, 2, 3, 4]
    print(total(*nums), nums)
    print(total(), total(5))
    pair = (9, 10)
    print(total(*pair))


if __name__ == "__main__":
    main()
