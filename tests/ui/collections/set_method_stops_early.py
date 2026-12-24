from collections.abc import Iterator


def digits(n: int) -> Iterator[int]:
    while n > 0:
        yield n % 10
        n //= 10


def of_an_iterator(seen: set[int]) -> bool:
    return seen.isdisjoint(digits(123))


def of_two_loops(seen: set[int]) -> bool:
    return seen.issuperset(x * y for x in (1, 2) for y in (3, 4))


def of_a_new_set(xs: list[int]) -> bool:
    return set(xs).issuperset(x + 1 for x in xs)


def main() -> None:
    print(of_an_iterator({1}), of_two_loops({3}), of_a_new_set([1]))


if __name__ == "__main__":
    main()
