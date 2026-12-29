def words(text: str) -> int:
    return len(text.split())


def read(body: bytes) -> int:
    return words(body)


def main() -> None:
    print(read(b"a b"), words(b"c"))


if __name__ == "__main__":
    main()
