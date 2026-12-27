def found(part: str | None, text: str) -> bool:
    return part in text


def missing(part: bytes | None, data: list[bytes]) -> bool:
    return part not in data[0]


def tested(part: str | None, text: str, names: list[str]) -> bool:
    return part in names and part is not None and part in text


def inside(part: str, text: str | None) -> bool:
    return part in text


def main() -> None:
    print(found("b", "abc"), inside("b", "abc"), missing(b"a", [b"abc"]), tested(None, "abc", ["b"]))


if __name__ == "__main__":
    main()
