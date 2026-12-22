def main() -> None:
    name = "utf-8"
    text = "abc"
    print(text.encode(name))
    print(text.encode("utf-16"))
    print(text.encode("utf-8", "surrogateescape"))
    print(b"abc".decode("nope"))
    print(b"abc".decode(errors=1))


if __name__ == "__main__":
    main()
