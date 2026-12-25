from pathlib import Path


def required(value: str, folders: list[Path], ends: list[str]) -> Path:
    return folders[0] / (value + ends[0])


def main() -> None:
    a, b = Path("a"), Path("b")
    print(required("x", (a, b), (".tex",)))


if __name__ == "__main__":
    main()
