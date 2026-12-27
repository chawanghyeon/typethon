from collections.abc import Callable, Iterator


def chain(n: int, *fs: Callable[[int], int]) -> int:
    for f in fs:
        n = f(n)
    return n


def named(n: int, **fs: Callable[[int], int]) -> dict[str, int]:
    return {name: f(n) for name, f in fs.items()}


def picked(name: str, **fs: Callable[[int], int]) -> int:
    return fs[name](1)


def steps(n: int, *fs: Callable[[int], int]) -> Iterator[int]:
    for f in fs:
        yield f(n)


def twice(n: int) -> int:
    return n * 2


def handed(n: int, *fs: Callable[[int], int]) -> int:
    return chain(n, *fs)


def main() -> None:
    k = 5
    print(chain(1, twice, lambda x: x + k, twice))
    print(chain(1), handed(3, twice, twice))
    print(named(3, a=twice, b=lambda x: x - k))
    print(picked("b", a=twice, b=lambda x: x - k))
    print(list(steps(4, twice, lambda x: -x)))


if __name__ == "__main__":
    main()
