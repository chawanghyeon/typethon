def main() -> None:
    for s in ["", "a", "abc", "é한x", "aaaa"]:
        print(s.replace("", "-"), s.replace("a", ""), s.replace("aa", "b"), s.replace("x", "yz"), s.replace("", ""))


if __name__ == "__main__":
    main()
