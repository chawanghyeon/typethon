import codecs
from codecs import BOM_UTF8, getincrementaldecoder, lookup

NAMES = (
    "utf-8",
    "UTF8",
    "Utf_8",
    " u8 ",
    "utf-8-sig",
    "latin-1",
    "L1",
    "ISO 8859-1",
    "iso8859.1",
    "utf.8",
    "ascii",
    "us-ascii",
    "646",
    "cp1252",
    "windows-1252",
    "utf-16",
    "big5",
    "Shift--JIS",
    "rot13",
    "hex",
    "no-such-codec",
    "",
    "\u20ac",
    "aliases",
)
TEXT = "a\xe9\u20ac\U0001f600z"
BROKEN = (
    b"\xff",
    b"a\xe2\x82",
    b"\xe2\x82\xe2",
    b"\xe2\x82\xe2\x82\xac",
    b"\xe2(\xf0",
    b"\xed\xa0",
    b"\xe0\x80",
    b"\xf0\x9f\x98",
    b"\xf4\x90",
    b"\xf5",
    b"\xc1",
    b"\x80\x80\x80\x80",
    b"ok\xc3",
)


def show_boms() -> None:
    print(BOM_UTF8, codecs.BOM, codecs.BOM_LE, codecs.BOM_BE, codecs.BOM_UTF16, codecs.BOM_UTF16_LE)
    print(codecs.BOM_UTF16_BE, codecs.BOM_UTF32, codecs.BOM_UTF32_LE, codecs.BOM_UTF32_BE)
    print(codecs.BOM32_LE, codecs.BOM32_BE, codecs.BOM64_LE, codecs.BOM64_BE)
    data = BOM_UTF8 + b"text"
    print(data.startswith(codecs.BOM_UTF8), data.removeprefix(BOM_UTF8))


def show_lookup() -> None:
    for name in NAMES:
        try:
            print(repr(name), codecs.lookup(name).name)
        except LookupError as e:
            print(repr(name), type(e).__name__, e)
    info = lookup("latin1")
    print(info.name)


def show_coded() -> None:
    print(codecs.encode(TEXT), codecs.encode(TEXT, "utf-8"), codecs.encode("caf\xe9", encoding="latin-1"))
    print(codecs.encode(TEXT, "ascii", "replace"), codecs.encode(TEXT, "ascii", errors="ignore"))
    print(codecs.encode(TEXT, "ascii", "xmlcharrefreplace"))
    print(codecs.decode(b"caf\xc3\xa9"), codecs.decode(b"caf\xe9", "latin-1"))
    print(codecs.decode(b"a\xff", "ascii", "ignore"))
    print(ascii(codecs.decode(b"a\xff", "utf-8", "replace")), codecs.decode(obj=b"x", encoding="ascii"))
    try:
        codecs.encode("a\xe9", "ascii")
    except UnicodeEncodeError as e:
        print(e)
    try:
        codecs.decode(b"a\xff", "utf-8")
    except UnicodeDecodeError as e:
        print(e)


def one_at_a_time(data: bytes) -> str:
    decoder = codecs.getincrementaldecoder("utf-8")()
    parts: list[str] = []
    for i in range(len(data)):
        parts.append(decoder.decode(data[i : i + 1]))
        print(ascii(parts[-1]), decoder.getstate())
    parts.append(decoder.decode(b"", final=True))
    return "".join(parts)


def show_strict(data: bytes) -> None:
    decoder = getincrementaldecoder("utf-8")()
    try:
        print(data, ascii(decoder.decode(data)), decoder.getstate())
        print(ascii(decoder.decode(b"", True)))
    except UnicodeDecodeError as e:
        print(data, e, decoder.getstate())


def show_lenient(data: bytes) -> None:
    replacing = getincrementaldecoder("UTF8")(errors="replace")
    ignoring = getincrementaldecoder("utf-8")("ignore")
    print(ascii(replacing.decode(data)), replacing.getstate(), ascii(replacing.decode(b"\xac", True)))
    print(ascii(ignoring.decode(data)), ignoring.getstate(), ascii(ignoring.decode(b"", True)))


def show_state() -> None:
    decoder = codecs.getincrementaldecoder("utf-8")()
    print(repr(decoder.decode(b"\xe2\x82")), decoder.getstate())
    kept = decoder.getstate()
    decoder.reset()
    print(decoder.getstate(), decoder.decode(b"plain"))
    decoder.setstate(kept)
    print(decoder.decode(b"\xac") == "\u20ac", decoder.getstate())


def main() -> None:
    show_boms()
    show_lookup()
    show_coded()
    print(one_at_a_time(TEXT.encode()) == TEXT)
    for data in BROKEN:
        show_strict(data)
        show_lenient(data)
    show_state()


if __name__ == "__main__":
    main()
