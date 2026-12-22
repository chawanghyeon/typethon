from collections import ChainMap


def main() -> None:
    first: dict[str, int] = {"a": 1}
    second: dict[str, int] = {"b": 2}
    cm: ChainMap[str, int] = ChainMap(first, second)
    cm["c"] = 3
    print(cm, first)


if __name__ == "__main__":
    main()
