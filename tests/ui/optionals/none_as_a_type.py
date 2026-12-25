def split(text: str) -> tuple[str, str] | tuple[None, None]:
    if ":" not in text:
        return None, None
    left, right = text.split(":", 1)
    return left, right


def main() -> None:
    print(split("a:b"))


if __name__ == "__main__":
    main()
