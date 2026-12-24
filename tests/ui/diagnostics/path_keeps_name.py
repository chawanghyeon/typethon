from pathlib import Path


def one(name: str) -> bool:
    name = Path(name)
    return name.exists()


def two(name: str) -> bool:
    text = name + "a"
    print(text)
    text = Path(name)
    return text.exists()


def same(first: str, second: str) -> bool:
    first, second = Path(first), Path(second)
    return first == second or first.exists()


def main() -> None:
    print(one("/nowhere/a"), two("/nowhere/b"), same("/nowhere/c", "/nowhere/d"))


if __name__ == "__main__":
    main()
