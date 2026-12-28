from itertools import combinations, combinations_with_replacement, islice, permutations


def tried(kind: int, r: int) -> None:
    xs = [1, 2, 3]
    try:
        if kind == 0:
            pairs = combinations(xs, r)
            print("made", kind, r)
            print(list(pairs))
        elif kind == 1:
            orders = permutations(xs, r=r)
            print("made", kind, r)
            print(list(orders))
        elif kind == 2:
            repeats = combinations_with_replacement(xs, r)
            print("made", kind, r)
            print(list(repeats))
        elif kind == 3:
            first = islice(xs, r)
            print("made", kind, r)
            print(list(first))
        else:
            stepped = islice(xs, 0, None, r)
            print("made", kind, r)
            print(list(stepped))
    except ValueError as e:
        print("ValueError", e)


def main() -> None:
    letters = ["a", "b", "c"]
    for kind in range(5):
        for r in (2, 0, -1):
            tried(kind, r)
    try:
        bounds = islice(letters, -1, 2)
        print("made")
        print(list(bounds))
    except ValueError as e:
        print("ValueError", e)
    print(list(permutations(["a", "b"], None)), list(islice(letters, None)))


if __name__ == "__main__":
    main()
