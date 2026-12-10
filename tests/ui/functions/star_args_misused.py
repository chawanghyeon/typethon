def total(*nums: int) -> int:
    return sum(nums)


def named(a: int, *, b: int) -> int:
    return a + b


def mixed() -> int:
    return total(1, "two")


def positional_keyword() -> int:
    return named(1, 2)


def missing_keyword() -> int:
    return named(1)


def keyword_for_star() -> int:
    return total(nums=(1, 2))


def starred_list() -> int:
    xs = [1, 2]
    return total(*xs)


def main() -> None:
    print(mixed(), positional_keyword(), missing_keyword(), keyword_for_star(), starred_list())


if __name__ == "__main__":
    main()
