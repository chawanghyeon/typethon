def header(line: bytes) -> tuple[bytes, bytes]:
    name, _, value = line.partition(b":")
    return name.strip().title(), value.strip()


def main() -> None:
    print(header(b"content-type: text/plain\r\n"), b"a=b=c".rpartition(b"="))
    print(b"abc".partition(b"-"), b"abc".rpartition(b"-"))
    print(b"\xff:\xfe:".partition(b":"), b"".partition(b"x"))
    print(b"a\nb\r\nc\rd\x0be\x85\n\n".splitlines(), b"a\nb\r\nc\r".splitlines(keepends=True), b"".splitlines())
    print(b"ab".ljust(5), b"ab".rjust(5, b"."), b"ab".center(5, b"\xff"), b"abc".center(6, b"*"), b"abc".ljust(2))
    print(b"-42".zfill(6), b"+7".zfill(1), b"\xc3\xa9".zfill(4), b"".zfill(2))
    print(b"a\tbc\td\n\te".expandtabs(), b"\xc3\xa9\tx".expandtabs(4), b"a\tb".expandtabs(0))
    print(b"hello wORLD it's 3rd".title(), b"hELLO \xc3".capitalize(), b"".capitalize(), b"aBc\xe9".swapcase())
    print(b"Hello World".istitle(), b"Hello world".istitle(), b"HEllo".istitle(), b"".istitle(), b"A1b".istitle())
    print(b"A1B".istitle())
    table = bytes.maketrans(b"abc", b"xyz")
    print(len(table), b"aabbcd".translate(table), b"aabbcd".translate(table, b"b"), b"a\r\nb".translate(None, b"\r\n"))
    print(b"abc".translate(None, delete=b"c"), b"abc".translate(table, delete=b""))
    data = b"one two one two"
    print(data.find(b"one", 1), data.find(b"two", 5, 8), data.rfind(b"one", 0, 5), data.index(b"two", -3))
    print(data.count(b"o"), data.count(b"o", 3), data.count(b"", 13), data.rindex(b"o", 0, -1), b"\xff\xfeA".find(b"A"))
    print(data.startswith((b"two", b"one")), data.endswith(b"two", 13))
    print(data.startswith(b"two", 4), data.endswith((b"x",)))
    try:
        print(data.index(b"one", 9))
    except ValueError as e:
        print("ValueError:", e)
    try:
        print(b"abc".translate(b"short"))
    except ValueError as e:
        print("ValueError:", e)
    try:
        print(bytes.maketrans(b"ab", b"x"))
    except ValueError as e:
        print("ValueError:", e)
    try:
        print(b"abc".partition(b""))
    except ValueError as e:
        print("ValueError:", e)
    try:
        print(b"abc".center(9, b"ab"))
    except TypeError:
        print("TypeError")


if __name__ == "__main__":
    main()
