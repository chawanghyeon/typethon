from pathlib import Path


def show(p: Path) -> str:
    return p.name


def main() -> None:
    text = "a/b"
    print(show(text))


if __name__ == "__main__":
    main()
