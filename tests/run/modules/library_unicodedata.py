import unicodedata
from unicodedata import category, normalize


def show_properties() -> None:
    letters = ["A", "a", "1", " ", "\n", "\u00e9", "\u0301", "\u05d0", "\u0661", "\uff21", "\uac00", "\u4e00"]
    for c in [*letters, "\u20ac", "("]:
        print(ascii(c), category(c), unicodedata.bidirectional(c), unicodedata.east_asian_width(c))
        print(unicodedata.combining(c), unicodedata.mirrored(c))
    for c in ["\U0001f600", "\u0378", "\ue000", "\u0345", "\u3099", "\u200d"]:
        print(ascii(c), category(c), repr(unicodedata.bidirectional(c)), unicodedata.combining(c))


def show_numbers() -> None:
    for c in ["7", "\u0667", "\u00b2", "\u00bd", "\u2167", "\u4e09", "\u2150", "x"]:
        print(ascii(c), unicodedata.decimal(c, -1), unicodedata.digit(c, -1), unicodedata.numeric(c, -1.0))
        print(unicodedata.decimal(c, None), unicodedata.digit(c, None), unicodedata.numeric(c, None))
    print(unicodedata.decimal("9"), unicodedata.digit("\u2460"), unicodedata.numeric("\u2153"))
    try:
        print(unicodedata.decimal("\u00b2"))
    except ValueError as error:
        print(error)
    try:
        print(unicodedata.digit("\u00bd"))
    except ValueError as error:
        print(error)
    try:
        print(unicodedata.numeric("x"))
    except ValueError as error:
        print(error)


def show_names() -> None:
    letters = ["A", "\u00df", "\uac01", "\ub611", "\uc544", "\ud7a3", "\u4e00", "\uf900", "\U0001f600"]
    for c in [*letters, "\u200d", "\u03a9"]:
        found = unicodedata.name(c)
        print(ascii(c), found, unicodedata.lookup(found) == c)
    print(unicodedata.name("\n", "none"), unicodedata.name("\n", None), unicodedata.name("b", "none"))
    try:
        print(unicodedata.name("\x00"))
    except ValueError as error:
        print(error)
    wanted = ["latin small letter a", "Greek Capital Letter Omega", "HANGUL SYLLABLE HIH", "CJK UNIFIED IDEOGRAPH-9FA5"]
    unknown = ["", "NO SUCH", "HANGUL SYLLABLE", "HANGUL SYLLABLE GAX", "CJK UNIFIED IDEOGRAPH-0041", "\u00e9"]
    for name in [*wanted, *unknown]:
        try:
            print(ascii(unicodedata.lookup(name)))
        except KeyError as error:
            print(ascii(str(error)))
    print(ascii(unicodedata.lookup("LINE FEED")), ascii(unicodedata.lookup("LATIN SMALL LETTER R WITH TILDE")))


def show_forms() -> None:
    texts = ["", "plain", "\u00e9", "e\u0301", "\u1e9b\u0323", "\u212b", "\ufb01", "\uac01", "\u0344"]
    more = ["\u1100\u1161\u11a8", "a\u0301\u0323", "q\u0307\u0323", "\uac00\u11a7", "\uf900", "\u00bd", "\ufdfa"]
    for text in [*texts, *more, "\U0001d15e", "\u0958", "\u1100\u0301\u1161"]:
        for form in ("NFC", "NFD", "NFKC", "NFKD"):
            made = normalize(form, text)
            print(form, ascii(text), ascii(made), unicodedata.is_normalized(form, text), len(made))
    print(normalize("NFC", "cafe\u0301 \u1112\u1161\u11ab") == "caf\u00e9 \ud55c")
    print(len(normalize("NFD", "\ud55c\uae00" * 100)), normalize("NFC", normalize("NFD", "\ud55c\uae00" * 3)))
    try:
        print(normalize("nfc", "a"))  # type: ignore
    except ValueError as error:
        print(error)
    try:
        print(unicodedata.is_normalized("NF", "a"))  # type: ignore
    except ValueError as error:
        print(error)


def show_refusals() -> None:
    for text in ("", "ab"):
        try:
            print(category(text))
        except TypeError:
            print("category takes one character")
        try:
            print(unicodedata.name(text))
        except TypeError:
            print("name takes one character")
    print(len(unicodedata.unidata_version.split(".")))


def main() -> None:
    show_properties()
    show_numbers()
    show_names()
    show_forms()
    show_refusals()


if __name__ == "__main__":
    main()
