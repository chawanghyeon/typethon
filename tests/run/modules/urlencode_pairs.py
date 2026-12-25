import urllib.parse
from urllib.parse import quote, urlencode


def main() -> None:
    pairs = [("a", "1 2"), ("b", "c:d"), ("a", "é&=")]
    print(urlencode(pairs), urlencode(pairs, safe=":"))
    print(urlencode([("n", 1), ("m", 2)]), urlencode({"n": 1.5, "m": 2.0}))
    print(urlencode((("a", "x"), ("b", "y"))), repr(urlencode([("a", "b")][:0])))
    print(urlencode({"k": ["1", "2"]}, doseq=True), urlencode({"k": "v w"}))
    print(urlencode(list({"q": "a b"}.items())))
    print(urlencode(pairs, quote_via=quote), urlencode({"a b": "c/d e"}, quote_via=quote))
    print(urlencode({"a b": "c/d"}, safe="/", quote_via=urllib.parse.quote_plus))


if __name__ == "__main__":
    main()
