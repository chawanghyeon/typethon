def main() -> None:
    for s in ["123", "12a", "", "abc", "ÄÖ", "٣٤", "²", "a1", " \t", "x y", "Ⅻ"]:
        print(s, s.isdigit(), s.isdecimal(), s.isalpha(), s.isalnum(), s.isnumeric(), s.isspace())
    text = "the cat sat on the mat"
    print(text.startswith("the"), text.startswith(""), text.endswith("mat"), text.endswith("cat"))
    print(text.find("at"), text.find("dog"), text.find(""), "héllo wörld".find("wö"))
    print(text.count("at"), text.count(""), "aaaa".count("aa"), "héé".count(""))
    print(text.replace("at", "og"), "ab".replace("", "-"), "aaa".replace("a", ""), "héé".replace("é", "e"))
    print(int("42"), int(" -17 "), int("+3"), int("1_000"), int("٣٤"), int("0007"), int("-9223372036854775808"))


if __name__ == "__main__":
    main()
