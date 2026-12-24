def read(text: str) -> int:
    held: int | None = None
    try:
        held = int(text)
    except ValueError:
        print("no number")
    return held + 1


def main() -> None:
    print(read("1"))


if __name__ == "__main__":
    main()
