def main() -> None:
    data = b"hello world, hello"
    print(data.rfind(b"hello"), data.rfind(b"zzz"), data.index(b"o"), data.rindex(b"o"))
    print(b"prefix-body".removeprefix(b"prefix-"), b"body.txt".removesuffix(b".txt"), b"x".removeprefix(b"y"))
    print(b"abc".removeprefix(b"abc"), b"abc".removesuffix(b""), b"".removesuffix(b"a"))
    print(b"abc".isalpha(), b"ab1".isalpha(), b"".isalpha(), b"123".isdigit(), b"12a".isdigit(), b"a1".isalnum())
    print(b" \t\n".isspace(), b"".isspace(), b"abc".islower(), b"aBc".islower(), b"ABC".isupper(), b"A1".isupper())
    print(b"abc".isascii(), b"\xc3\xa9".isascii(), b"".isascii(), b"1".islower(), b"".isupper())
    parts = [b"a=1", b"b=22"]
    for part in parts:
        print(part.index(b"="), part.rfind(b"="), part.removeprefix(b"a="))
    try:
        print(b"abc".index(b"z"))
    except ValueError as e:
        print("ValueError:", e)
    try:
        print(b"abc".rindex(b"z"))
    except ValueError as e:
        print("ValueError:", e)


if __name__ == "__main__":
    main()
