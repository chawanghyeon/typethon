def read(data: bytes, codec: str) -> str:
    try:
        return data.decode("ascii") if codec == "ascii" else data.decode("utf-8")
    except UnicodeDecodeError as e:
        return f"{e.encoding} {e.start} {e.end} {e.reason}: {data[e.start : e.end]!r}"


def written(text: str) -> str:
    try:
        return repr(text.encode("ascii"))
    except UnicodeEncodeError as e:
        return f"{e.encoding} {e.start} {e.end} {e.reason}: {text[e.start : e.end]}"


def by_base(data: bytes) -> int:
    try:
        return len(data.decode())
    except ValueError as e:
        if isinstance(e, UnicodeDecodeError):
            return -e.start
        return -1000


def main() -> None:
    for data in (b"plain", b"ab\xff", b"abc\xe2\x82", b"\xed\xa0\x80"):
        print(read(data, "utf-8"), "|", read(data, "ascii"))
    for text in ("plain", "caf\u00e9", "\u20ac\u20ac x"):
        print(written(text))
    print(by_base(b"ok"), by_base(b"ok\xff"))


if __name__ == "__main__":
    main()
