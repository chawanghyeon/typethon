def numbers(texts: list[str]):
    for text in texts:
        if text.isdigit():
            yield int(text)
        else:
            yield None


def gaps(texts: list[str]):
    yield None
    for text in texts:
        yield text


def found(names: list[str], ages: dict[str, int]):
    yield 0
    for name in names:
        yield ages.get(name)


def main() -> None:
    for number in numbers(["4", "x", "10"]):
        print("missing" if number is None else number + 1)
    for text in gaps(["a", "b"]):
        print("-" if text is None else text.upper())
    for age in found(["ann", "bob"], {"ann": 3}):
        print("unknown" if age is None else age + 1)


if __name__ == "__main__":
    main()
