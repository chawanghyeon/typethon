from pathlib import Path


def kind(p: Path | str | None) -> str:
    return type(p).__name__


def main() -> None:
    print(kind(Path("a")), type(Path("a")))


if __name__ == "__main__":
    main()
