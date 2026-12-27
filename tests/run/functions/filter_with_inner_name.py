def main() -> None:
    banned = [2, 3]
    xs = [1, 2, 3, 4]
    print([n for n in filter(lambda x: all(n != x for n in banned), xs)])
    print([n for n in map(lambda x: sum(n * x for n in banned), xs)])
    print([n * 2 for n in filter(lambda n: n not in [n + 1 for n in banned], xs) if n > 1])
    print([a + b for a, b in map(lambda x: (x, max([b * x for b in banned])), xs)])
    print([n for n in filter(lambda x: x not in banned, xs)])
    for n in filter(lambda x: any(n == x for n in banned), xs):
        print(n)
    names = ["ann", "bob"]
    print([n.upper() for n in filter(lambda name: any(n == "b" for n in name), names)])


if __name__ == "__main__":
    main()
