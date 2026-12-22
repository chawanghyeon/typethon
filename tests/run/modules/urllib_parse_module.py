import urllib.parse


def first_query(url: str, key: str) -> str:
    query = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
    found = query.get(key)
    if found is None:
        return "missing"
    return found[0]


def main() -> None:
    url = "https://example.com/search path/é?q=a b&lang=en&q=c#top"
    parts = urllib.parse.urlsplit(url)
    print(repr(parts), parts.hostname, parts.port)
    print(urllib.parse.quote(parts.path), urllib.parse.quote_plus("x y/z"), urllib.parse.unquote("%41%20b"))
    print(first_query(url, "q"), first_query(url, "lang"), first_query(url, "none"))
    print(urllib.parse.urljoin(url, "../x?y=1"), urllib.parse.urldefrag(url).fragment)
    print(urllib.parse.urlencode({"a": "1 2", "b": "é"}), urllib.parse.urlencode({"a": ["x", "y"]}, doseq=True))
    print(urllib.parse.urlunparse(("http", "h", "/p", "", "q=1", "")), urllib.parse.parse_qsl("a=1&b=%20"))


if __name__ == "__main__":
    main()
