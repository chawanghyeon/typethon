from collections import defaultdict


def main() -> None:
    d: defaultdict[str, int] = defaultdict(lambda: 5)
    print(d["a"])


if __name__ == "__main__":
    main()
