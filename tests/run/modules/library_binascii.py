import binascii
from binascii import hexlify, unhexlify

DATA = b"typethon \x00\xff\x7f"
ENCODED = (
    "",
    "YQ==",
    "YWI=",
    "YWJj",
    "YWJj\n",
    "Y Q = =",
    "YQ==YWJj",
    "YQ==Yg==",
    "YWI=YWI=",
    "YWJj====",
    "YWJj=",
    "YWJj=YWJj",
    "YWJj=!",
    "YQ",
    "YWI",
    "YQ=",
    "YQ=a",
    "YQ=!",
    "YQ===",
    "YWI==",
    "YWI=!",
    "Y",
    "Y=",
    "Y==",
    "Y=!",
    "YWJjY",
    "=",
    "=YQ==",
    "====",
    "!!!!",
    "YW!Jj",
    "-_-_",
    "+/+/",
    "YR==",
)
HEX = ("", "00ff", "00FF", "0", "abc", "zz", "0g", " 0", "a b ", "0x10")


def show_base64(text: str, strict: bool) -> None:
    try:
        plain = binascii.a2b_base64(text, strict_mode=strict)
        print(repr(text), strict, plain, plain == binascii.a2b_base64(text.encode(), strict_mode=strict))
    except binascii.Error as e:
        print(repr(text), strict, f"{type(e).__name__}: {e}")


def show_hex(text: str) -> None:
    try:
        print(repr(text), unhexlify(text), binascii.a2b_hex(text.encode("ascii")))
    except binascii.Error as e:
        print(repr(text), f"{type(e).__name__}: {e}")


def show_separated(sep: str) -> None:
    try:
        print(repr(sep), hexlify(DATA, sep), hexlify(DATA, sep, 4), hexlify(DATA, sep, -4), hexlify(DATA, sep, 0))
    except ValueError as e:
        print(repr(sep), f"{type(e).__name__}: {e}")


def show_hexlify() -> None:
    print(hexlify(DATA), binascii.b2a_hex(DATA), hexlify(b""))
    print(hexlify(DATA, b"-"), hexlify(DATA, sep=":"), hexlify(DATA, sep=b" ", bytes_per_sep=2))
    print(binascii.b2a_hex(DATA, "_", 3))
    for sep in (":", "", "--", "\xe9"):
        show_separated(sep)


def show_b2a() -> None:
    for size in range(7):
        packed = binascii.b2a_base64(DATA[:size])
        print(packed, binascii.b2a_base64(DATA[:size], newline=False), binascii.a2b_base64(packed) == DATA[:size])


def show_checksums() -> None:
    print(binascii.crc32(b""), binascii.crc32(b"hello"), binascii.crc32(b"lo", binascii.crc32(b"hel")))
    print(binascii.crc32(DATA, 4294967295))
    print(binascii.crc_hqx(b"", 0), binascii.crc_hqx(b"123456789", 0), binascii.crc_hqx(b"123456789", 0xFFFF))
    print(binascii.crc_hqx(DATA, 70000), binascii.crc_hqx(b"6789", binascii.crc_hqx(b"12345", 0)))


def show_errors() -> None:
    try:
        unhexlify("\u20ac0")
    except ValueError as e:
        print(f"{type(e).__name__}: {e}")
    try:
        binascii.a2b_base64("\u20ac")
    except ValueError as e:
        print(f"{type(e).__name__}: {e}")
    try:
        raise binascii.Incomplete("half a line")
    except binascii.Incomplete as e:
        print(type(e).__name__, e)
    try:
        unhexlify(b"123")
    except ValueError as e:
        print("a ValueError too:", e)


def main() -> None:
    show_hexlify()
    for text in HEX:
        show_hex(text)
    show_b2a()
    for text in ENCODED:
        show_base64(text, False)
        show_base64(text, True)
    show_checksums()
    show_errors()


if __name__ == "__main__":
    main()
