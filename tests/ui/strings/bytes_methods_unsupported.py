def main() -> None:
    data = b"abc"
    print(data.copy())
    print(data.casefold())
    print(b",".join(x for x in [b"a", b"b"]))
    print(bytes("abc"))


if __name__ == "__main__":
    main()
