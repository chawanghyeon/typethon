from pathlib import Path


def main() -> None:
    p = Path("a/b")
    print(repr(p))
    print([p])


if __name__ == "__main__":
    main()
