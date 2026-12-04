def main() -> None:
    for s in ["a", "ab", "héé", "", "abcdef"]:
        print(
            "[" + s.ljust(4) + "]", "[" + s.rjust(4, "*") + "]", "[" + s.center(5) + "]", s.center(4, "é"), s.zfill(3)
        )
    print("-42".zfill(5), "+7".zfill(4), "x".zfill(0), "abc".index("c"), "héllo".index("l"))
    print("|" + "mid".center(10, "=") + "|", "[" + "a".center(2) + "]", "[" + "ab".center(5) + "]")


if __name__ == "__main__":
    main()
