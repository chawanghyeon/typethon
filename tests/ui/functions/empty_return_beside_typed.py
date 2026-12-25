def words(text: str):
    if not text:
        return []
    return text.split()


def main() -> None:
    print(words(""), words("a b"))


if __name__ == "__main__":
    main()
