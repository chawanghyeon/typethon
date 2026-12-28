def start(at: int) -> int | None:
    print("start", at)
    return at if at > 0 else None


def end(at: int) -> int:
    print("end", at)
    return at


def table(kept: bool) -> bytes | None:
    print("table", kept)
    return None if kept else bytes.maketrans(b"a", b"o")


def drop(data: bytes) -> bytes:
    print("drop", data)
    return data


def main() -> None:
    print("banana".find("a", start(0), end(6)), "banana".find("a", start(2), end(6)))
    print("banana".count("a", None if end(6) > 6 else end(2), end(5)))
    print(b"banana".translate(table(True), drop(b"n")), b"banana".translate(table(False), drop(b"b")))


if __name__ == "__main__":
    main()
