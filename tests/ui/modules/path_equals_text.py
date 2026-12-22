from pathlib import Path


def main() -> None:
    p = Path("a/b")
    print(p == "a/b")


if __name__ == "__main__":
    main()
