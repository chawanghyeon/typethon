def main() -> None:
    d = {"a": 1, "b": 2}
    for p in d.items():
        print(p, p[0], p[1])
    print([p for p in d.items()], [str(p[1]) for p in d.items()])
    print([list(p) for p in d.items()])
    print([[str(c) for c in p] for p in d.items()])
    for i, p in enumerate(d.items()):
        print(i, p)


if __name__ == "__main__":
    main()
