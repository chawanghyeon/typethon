from collections import ChainMap


def main() -> None:
    options: ChainMap[str, int] = ChainMap({"debug": 1}, {"level": 2}, {"level": 9, "size": 3})
    outer = options.parents
    outer["level"] = 5
    outer["color"] = 7
    print(outer["level"], outer["color"], len(outer))
    print(options["level"], "color" in options, len(options))
    del outer["level"]
    print(options["level"], outer["level"])


if __name__ == "__main__":
    main()
