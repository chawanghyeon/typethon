import sys

DEBUG = False
LEVELS: list[str] = []


def shown(text: str) -> str:
    return f"{text} {DEBUG} {LEVELS}"


def main(argv: list[str] | None = None) -> int:
    given = ["none"] if argv is None else argv
    print(shown(" ".join(given)))
    return 0 if argv is None else len(argv)


if __name__ == "__main__":
    DEBUG = True
    count = main(["a", "b"])
    LEVELS.append(str(count))
    for step in range(count):
        print(step)
    sys.exit(main())
