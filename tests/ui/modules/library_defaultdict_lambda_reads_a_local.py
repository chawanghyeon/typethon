from collections import defaultdict


def main() -> None:
    start = 5
    d: defaultdict[str, int] = defaultdict(lambda: start)
    print(d["a"])


if __name__ == "__main__":
    main()
