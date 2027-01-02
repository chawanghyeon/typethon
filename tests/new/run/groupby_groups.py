from itertools import groupby


def main() -> None:
    for k, group in groupby([1, 1, 2]):
        print(k, [n + 1 for n in group])
    for k, group in groupby([1, 1, 2]):
        for n in group:
            print(k, n)
    for k, group in groupby([1, 1, 2]):
        print(sum(group), k)
    for k, group in groupby([1, 1, 2]):
        print(sum(1 for _ in group), next(group, 0))
    print([(k, len(list(g))) for k, g in groupby("aabc")])
    print([[x for x in g] for _, g in groupby("aabc")])


if __name__ == "__main__":
    main()
