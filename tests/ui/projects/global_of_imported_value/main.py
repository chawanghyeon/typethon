from state import level, names, seen, shown

for step in range(3):
    seen += step


def raise_level() -> None:
    global level
    level = level + 4


def fresh() -> None:
    global names
    names = [name for name in names if name]


def main() -> None:
    raise_level()
    fresh()
    print(level, shown(), seen)


if __name__ == "__main__":
    main()
