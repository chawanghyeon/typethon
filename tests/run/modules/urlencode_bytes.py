from urllib.parse import quote, quote_plus, urlencode


def main() -> None:
    print(urlencode({"q": b"x y&z", "r": b""}))
    pairs: list[tuple[str, bytes]] = [("a", b"1"), ("b c", b"\xff/ +")]
    print(urlencode(pairs), urlencode(pairs, safe="/"))
    print(urlencode(pairs, quote_via=quote), urlencode(pairs, quote_via=quote_plus))
    print(urlencode({"k": b"a b/"}, safe="/", quote_via=quote), urlencode({"k": "a b/"}, safe="/", quote_via=quote))
    print(urlencode({"n": 1, "m": 2}, quote_via=quote), urlencode([("t", "é ~")], quote_via=quote_plus))


if __name__ == "__main__":
    main()
