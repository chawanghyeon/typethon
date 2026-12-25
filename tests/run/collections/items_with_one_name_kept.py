def main() -> None:
    d = {"a": [1], "b": [2, 3]}
    for p in d.items():
        print(p[0], len(p[1]))
    for p in d.items():
        if p[1]:
            print(p[0] + "!", [x + 1 for x in p[1]])
    print({p[0]: len(p[1]) for p in d.items() if p[1]})
    print([p[0] for p in d.items() for x in p[1] if x > 1])
    for i, p in enumerate(d.items(), 1):
        print(i, p[0], p[1])
    n = {"x": 2, "y": 1}
    print(sorted((p[1], p[0]) for p in n.items()), max(p[1] for p in n.items()))
    print(max(n.items(), key=lambda p: p[1]), [p for p in sorted(n.items())])
    print([p for p in n.items()])


if __name__ == "__main__":
    main()
