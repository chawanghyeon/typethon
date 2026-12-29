from itertools import takewhile


def main() -> None:
    words = ["flower", "flow", "flöwn"]
    print(list(zip(*words, strict=False)), ["".join(c) for c in zip(*words, strict=False)])
    print("".join(cs[0] for cs in takewhile(lambda cs: len(set(cs)) == 1, list(zip(*words, strict=False)))))
    none: list[str] = []
    print(list(zip(*none, strict=False)))
    for column in zip(*["ab", "cd"], strict=False):
        print(column, len(column))


if __name__ == "__main__":
    main()
