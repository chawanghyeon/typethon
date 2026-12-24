from io import BytesIO, StringIO


def shown(out: StringIO, raw: BytesIO) -> str:
    return out.getvalue() + str(len(raw.getvalue()))


def main() -> None:
    out, raw = StringIO("abc"), BytesIO()
    print(shown(out, raw))
    out.write("x")
    raw.write(b"12")
    raw.write(b"345")
    print(shown(out, raw), out.getvalue(), raw.getvalue())
    out.seek(0, 2)
    out.write("yz")
    print(shown(out, raw), raw.getvalue())


if __name__ == "__main__":
    main()
