import itertools


def main() -> None:
    try:
        itertools.islice([1], -1)
    except ValueError as error:
        print(error)
    try:
        list(itertools.combinations([1], -1))
    except ValueError as error:
        print(error)
    print(list(itertools.chain.from_iterable([[1, 2], [3]])))
    print(list(itertools.chain.from_iterable([0] * n for n in range(3))))
    print(list(itertools.chain.from_iterable(["ab", "c"])))
    lists = [[1], [2, 3]]
    print(list(itertools.chain(*lists)))
    print(list(itertools.zip_longest([1], [2, 3], ["a", "b", "c"])), list(itertools.zip_longest([1], [2, 3], [4, 5, 6], fillvalue=0)))
    for a, b in itertools.combinations([1, 2, 3], 2):
        print(a + b)
    for text in itertools.chain.from_iterable([("a", "b"), ("c", "d")]):
        print(text)
    c = itertools.count(5)
    print(next(c), next(c))
    print(list(itertools.starmap(pow, [(2, 3)])), list(itertools.starmap(max, [(2, 3)])))
    print(list(itertools.accumulate([1, 5, 2], max)))


if __name__ == "__main__":
    main()
