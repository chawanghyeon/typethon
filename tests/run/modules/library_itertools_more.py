import itertools
from itertools import (
    chain,
    combinations_with_replacement,
    compress,
    filterfalse,
    product,
    starmap,
    zip_longest,
)


def power(base: int, exponent: int) -> int:
    return base**exponent


def odd(n: int) -> bool:
    return n % 2 == 1


def chains() -> None:
    first = [1, 2]
    second = [3]
    third = [4, 5, 6]
    fourth = [7]
    print(list(chain(first, second, third)), list(chain(first, fourth, second, third)))
    print(list(itertools.chain(["a"], ["b", "c"], ["d"])))
    names = ["x", "y"]
    more = ["z"]
    last = ["w", "v"]
    print(list(chain(names, more, last, ["u"])))


def products() -> None:
    xs = [1, 2]
    letters = ["a", "b"]
    flags = [True, False]
    print(list(product(xs, letters, flags)))
    print(list(product(xs, repeat=2)), len(list(product(letters, repeat=3))))
    print(list(itertools.product(xs, repeat=2)))


def longest() -> None:
    a = [1, 2, 3]
    b = [10]
    c = [100, 200]
    print(list(zip_longest(a, b, c)), list(zip_longest(a, b, c, fillvalue=0)))
    print(list(zip_longest(a, b)), list(zip_longest(a, b, fillvalue=-1)))
    words = ["u", "v"]
    one = ["w"]
    print(list(zip_longest(words, words, one, fillvalue="-")), list(zip_longest(one, one, words)))


def selections() -> None:
    print(list(starmap(power, [(2, 3), (3, 2), (10, 0)])), list(starmap(lambda a, b: a + b, [(1, 2), (3, 4)])))
    print(list(filterfalse(odd, [1, 2, 3, 4, 5, 6])), list(filterfalse(lambda n: n > 2, [1, 2, 3, 4])))
    print(list(compress(["a", "b", "c", "d"], [True, False, True])), list(compress([1, 2], [False, False])))
    print(list(combinations_with_replacement([1, 2, 3], 2)), list(combinations_with_replacement(["a", "b"], 3)))
    print(list(combinations_with_replacement([1, 2], 0)), list(combinations_with_replacement([1, 2], 1)))
    print(len(list(combinations_with_replacement([0, 1, 2, 3], 3))))


def main() -> None:
    chains()
    products()
    longest()
    selections()
    try:
        print(list(combinations_with_replacement([1], -1)))
    except ValueError as e:
        print(e)


if __name__ == "__main__":
    main()
