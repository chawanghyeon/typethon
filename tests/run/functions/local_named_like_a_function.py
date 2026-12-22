from collections.abc import Callable


def total(xs: list[int]) -> int:
    result = 0
    for x in xs:
        result += x
    return result


def result(name: str) -> str:
    return name.upper()


def average(xs: list[int], count: int) -> float:
    total = 0.0
    for x in xs:
        total += x
    return total / count


def count(words: list[str]) -> int:
    main = 0
    for result in words:
        main += len(result)
    return main


def labels(count: int) -> list[str]:
    return [f"{total}{count}" for total in range(count)]


def twice(total: Callable[[list[int]], int], xs: list[int]) -> int:
    return total(xs) * 2


def main() -> None:
    print(twice(lambda xs: xs[0], [5, 6]))
    print(total([1, 2]), result("a"), average([1, 2], 2), count(["ab", "c"]), labels(2))
    try:
        print(1 // (total([]) or 0))
    except ZeroDivisionError as count_error:
        print(count_error)


if __name__ == "__main__":
    main()
