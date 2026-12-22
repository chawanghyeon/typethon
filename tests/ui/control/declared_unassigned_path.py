def label(n: int) -> str:
    text: str
    if n > 0:
        text = "pos"
    return text


def never() -> int:
    x: int
    return 1


def main() -> None:
    print(label(1), never())


if __name__ == "__main__":
    main()
