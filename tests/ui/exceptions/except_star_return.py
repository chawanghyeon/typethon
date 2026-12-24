def parsed(text: str) -> int:
    try:
        n = int(text)
    except* ValueError:
        return -1
    return n


def main() -> None:
    print(parsed("x"))


if __name__ == "__main__":
    main()
