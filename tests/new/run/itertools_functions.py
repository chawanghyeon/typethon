import itertools
from collections.abc import Iterator
from itertools import accumulate, chain, count, groupby, islice, pairwise, product


def loud(n: int) -> Iterator[int]:
    for i in range(n):
        print("give", i)
        yield i


def main() -> None:
    print(list(chain([1, 2], (3,), range(4, 6))), list(chain("ab", "c")))
    print(list(chain([1], [2], [3], [4], [5])))
    it = loud(6)
    print(list(islice(it, 2)), next(it), list(islice(it, 1, None)))
    for a, b in zip(count(1), "xyz"):
        print(a, b)
    print(list(islice(count(0.5, 0.25), 3)), list(islice(itertools.count(step=3), 2, 9, 3)))
    print(list(accumulate([1, 2, 3])), list(accumulate([1, 2, 3], lambda a, b: a * b)))
    print(list(accumulate([1, 2, 3], initial=10)), list(accumulate(["a", "b"], lambda n, s: n + len(s), initial=0)))
    print(list(pairwise("abcd")), list(product([1, 2], "ab")))
    print(list(product("ab", repeat=2)), list(product([1], [2], [3, 4])), list(product([1], [2], [3], [4, 5])))
    for key, group in groupby("aabbbc"):
        print(key, list(group))
    for size, words in groupby(["a", "b", "cc", "d"], key=len):
        print(size, len(list(words)), list(words) == [])
    print({k: list(g) for k, g in groupby([1, 1, 2], lambda n: n % 2)})
    print(list(itertools.takewhile(lambda n: n < 3, count())), list(itertools.dropwhile(lambda n: n < 3, range(5))))
    print(list(itertools.filterfalse(lambda n: n % 2, range(5))), list(itertools.compress("abcd", [1, 0, 1])))
    print(list(itertools.starmap(lambda a, b: a ** b + 0.5, [(2, 3), (3, 2)])), list(itertools.repeat("x", 2)), list(itertools.repeat(1, times=3)))
    print(list(islice(itertools.cycle("ab"), 5)), list(islice(itertools.cycle(loud(2)), 5)))
    print(list(itertools.combinations("abcd", 2)), list(itertools.combinations([1, 2], 3)), list(itertools.combinations([1], 0)))
    print(list(itertools.combinations_with_replacement("abc", 2)))
    print(list(itertools.permutations([1, 2, 3])), list(itertools.permutations("abc", 2)), list(itertools.permutations("ab", 0)))
    print(list(itertools.zip_longest([1, 2, 3], "ab")), list(itertools.zip_longest([1], [2, 3], fillvalue=0)))


if __name__ == "__main__":
    main()
