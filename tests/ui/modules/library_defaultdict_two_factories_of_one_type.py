from collections import defaultdict


def show(d: defaultdict[str, list[int]]) -> None:
    print(len(d))


def main() -> None:
    a: defaultdict[str, list[int]] = defaultdict(list)
    b: defaultdict[str, list[int]] = defaultdict(lambda: [0])
    a["x"].append(1)
    b["x"].append(1)
    show(a)
    show(b)


if __name__ == "__main__":
    main()
