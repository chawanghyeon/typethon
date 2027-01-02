import unicodedata


def main() -> None:
    for letter in ("é", "ﬁ", "a", "Å", "½"):
        parts = unicodedata.decomposition(letter)
        print(letter, parts, unicodedata.name(letter), unicodedata.category(letter))
    made = unicodedata.normalize("NFD", "crème brûlée 한글 ①")
    print(len(made), "".join(c for c in made if not unicodedata.combining(c)), unicodedata.normalize("NFKC", made))
    print(unicodedata.normalize("NFC", made) == "crème brûlée 한글 ①", unicodedata.is_normalized("NFC", made))
    price = unicodedata.digit("x", None)
    print(price, unicodedata.numeric("½") + 1, unicodedata.decimal("٣", 0))
    for name in ("greek small letter pi", "HANGUL SYLLABLE HAN", "LINE FEED", "no such letter"):
        try:
            print(ascii(unicodedata.lookup(name)))
        except KeyError as error:
            print(error)


if __name__ == "__main__":
    main()
