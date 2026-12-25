from pathlib import Path


def shown(*args: Exception | str | Path) -> str:
    return ", ".join([str(a) for a in args])


def main() -> None:
    print(shown("a", Path("b/c"), ValueError("d")))


if __name__ == "__main__":
    main()
