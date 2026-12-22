from collections import defaultdict


def make(n: int) -> list[int]:
    return [n]


def main() -> None:
    d: defaultdict[str, list[int]] = defaultdict(make)
    print(len(d))


if __name__ == "__main__":
    main()
