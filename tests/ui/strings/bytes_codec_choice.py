def main() -> None:
    number = 8
    text = "abc"
    print(text.encode(number))
    print(text.encode("utf-32"))
    print(b"abc".decode("utf-8", "surrogateescape"))
    print(b"abc".decode("nope"))
    print(b"abc".decode(errors=1))


if __name__ == "__main__":
    main()
