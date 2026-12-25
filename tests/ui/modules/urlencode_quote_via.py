from urllib.parse import quote, urlencode


def main() -> None:
    print(urlencode({"a": "b"}, quote_via=str.upper))
    print(urlencode({"a": ["b", "c"]}, doseq=True, quote_via=quote))


if __name__ == "__main__":
    main()
