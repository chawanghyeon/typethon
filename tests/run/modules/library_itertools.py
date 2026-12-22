from itertools import (
    accumulate,
    chain,
    combinations,
    count,
    cycle,
    dropwhile,
    groupby,
    islice,
    pairwise,
    permutations,
    product,
    repeat,
    takewhile,
    zip_longest,
)


def add(a: int, b: int) -> int:
    return a + b


def longer(a: str, b: str) -> str:
    return a if len(a) >= len(b) else b


def small(n: int) -> bool:
    return n < 3


def parity(n: int) -> int:
    return n % 2


def first_letter(word: str) -> str:
    return word[0]


def main() -> None:
    print(list(chain([1, 2], [3])), list(chain("ab", "cd")), list(chain({7}, [8, 9])))
    print(list(chain.from_iterable([[1], [], [2, 3]])), list(chain.from_iterable([["x", "y"], ["z"]])))
    print(list(pairwise([1, 2, 3, 4])), list(pairwise(["a", "b"])), list(pairwise([5])))
    print(list(product([1, 2], ["a", "b"])), list(product([1], [2, 3])), list(product([1, 2], [3.5])))
    print(list(islice([5, 6, 7, 8], 2)), list(islice(["a"], 5)), list(islice([1, 2], 0)))
    for i in count(3, 2):
        if i > 9:
            break
        print(i)
    print(list(repeat("x", 3)), list(repeat(1, 0)))
    for n, c in enumerate(repeat("z")):
        if n == 2:
            break
        print(n, c)
    print(list(accumulate([1, 2, 3, 4], add)), list(accumulate(["a", "bcd", "ef"], longer)))
    print(list(accumulate([1, 2, 3, 4])), list(accumulate([5])), list(accumulate([0, 0])))
    print(
        list(islice([1, 2, 3, 4, 5, 6], 1, 5, 2)), list(islice([1, 2, 3], 1, None)), list(islice(["a", "b", "c"], 0, 2))
    )
    for n, c in enumerate(cycle(["a", "b"])):
        if n == 4:
            break
        print(n, c)
    print(list(takewhile(small, [1, 2, 3, 1])), list(dropwhile(small, [1, 2, 3, 1])))
    print(list(zip_longest([1, 2, 3], [4])), list(zip_longest(["a"], [1, 2])))
    nothing: list[int] = []
    print([(k, len(list(g))) for k, g in groupby([1, 1, 2, 3, 3, 1])], list(groupby(nothing)))
    words = [["a", "b"], ["c"]]
    print(list(chain(words[0], words[1])), list(chain.from_iterable(words)))
    print(list(zip_longest([1, 2, 3], [4], fillvalue=0)), list(zip_longest(["a"], ["b", "c"], fillvalue="-")))
    print([(k, list(g)) for k, g in groupby([1, 1, 2, 3, 3, 1], parity)])
    print([(k, list(g)) for k, g in groupby(["ant", "ape", "bee", "cat", "cow"], first_letter)])
    print(list(combinations([1, 2, 3], 2)), list(combinations([1, 2, 3], 0)), list(combinations([1, 2], 3)))
    print(list(combinations(["a", "b", "c", "d"], 3)))
    print(list(permutations([1, 2, 3], 2)), list(permutations([1, 2, 3])), list(permutations([1, 2], 3)))
    print(list(permutations(["x", "y"], 0)), len(list(permutations([1, 2, 3, 4]))))


if __name__ == "__main__":
    main()
