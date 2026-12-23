from collections import ChainMap


def main() -> None:
    settings: ChainMap[str, int] = ChainMap({"a": 1}, {"b": 2}, {"b": 3, "c": 4})
    print(settings.setdefault("b", 9), settings.setdefault("c", 9), settings.setdefault("a", 9))
    print(settings)
    print(settings.setdefault("d", 9), settings.setdefault("d", 10), settings)


if __name__ == "__main__":
    main()
