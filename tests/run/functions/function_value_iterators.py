from collections.abc import Callable, Iterator


def mapped(f: Callable[[int], int], xs: list[int]) -> Iterator[int]:
    for x in xs:
        yield f(x)


def words(f: Callable[[str], str], n: int) -> list[str]:
    return [f(str(i)) for i in range(n)]


def main() -> None:
    names = ["a", "b"]
    offset = [10]
    xs = [1, 2, 3]
    it = mapped(lambda v: v + offset[0], xs)
    print(next(it))
    total = 0
    for v in it:
        total += v
    print(total)
    print(words(lambda s: s + names[0], 3))
    tag = "x"

    def tagged(s: str) -> str:
        return tag + s + names[-1]

    print(words(tagged, 2))
    names.append("c")
    print(words(tagged, 2))


if __name__ == "__main__":
    main()
