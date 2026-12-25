from pathlib import Path


def weigh(name: str) -> float | None:
    return float(len(name)) if name else None


def size(path: Path) -> int:
    return len(path.name)


def main() -> None:
    result = weigh("abc")
    print(f"{result:.2f} g")
    where = "/tmp/a.txt"
    print(size(where))


if __name__ == "__main__":
    main()
