import string

DROP = str.maketrans("", "", string.punctuation)
SWAP = str.maketrans({"ä": "ae", "ö": "oe", "ß": None})
NAMES: dict[str, str | None] = {"a": "1", "b": None}


def slug(text: str) -> str:
    return text.lower().translate(SWAP).translate(DROP).strip()


def main() -> None:
    print(slug("Äpfel, Öl & Straße!"), DROP[33], len(DROP), SWAP)
    table = str.maketrans("ab", "xy")
    print("abcab".translate(table), table, table.get(97))
    print("cab".translate(str.maketrans(NAMES)), "a-b".translate({45: "+", 97: "é"}))
    print("abc".translate(str.maketrans({97: "x", 99: "zz"})), "aé".translate({233: 101}))
    print("a-b_c".translate({45: None, 95: "="}), "ab".translate(str.maketrans({"a": 98, "b": "xx", "c": None})))
    mixed: dict[int, int | str | None] = {97: 98, 98: "xx", 99: None}
    print("abcd".translate(mixed))
    for a, b in [("ab", "c"), ("", "")]:
        try:
            print(str.maketrans(a, b))
        except ValueError as err:
            print(err)
    try:
        print(str.maketrans({"ab": 1}))
    except ValueError as err:
        print(err)
    try:
        print("a".translate({97: 0x110000}))
    except ValueError as err:
        print(err)


if __name__ == "__main__":
    main()
