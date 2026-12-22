def main() -> None:
    table = str.maketrans("ab", "xy")
    print("abc".translate(table))
    print("abc".translate({97: "x"}))
    print("abc".translate(str.maketrans({"a": "x"})))
    print("abc".translate(str.maketrans("a")))
    print("abc".upper(str.maketrans("a", "b")))


if __name__ == "__main__":
    main()
