from urllib.parse import (
    ParseResult,
    SplitResult,
    parse_qs,
    parse_qsl,
    quote,
    quote_from_bytes,
    quote_plus,
    unquote,
    unquote_plus,
    unquote_to_bytes,
    urldefrag,
    urlencode,
    urljoin,
    urlparse,
    urlsplit,
    urlunparse,
    urlunsplit,
)


def urls() -> list[str]:
    return [
        "https://user:pw@Example.COM:8080/a/b;p=1/c;x?q=1&r=2#frag",
        "http://example.com",
        "//host/path?x=1",
        "mailto:someone@example.com",
        "/relative/path?x#y",
        "file:///etc/passwd",
        "HTTP://EXAMPLE.com/Path",
        "http://[::1]:8000/x",
        "ftp://u@h/dir/f.txt;type=a",
        "?only=query",
        "#only-fragment",
        "  http://padded.example/ok\t\n",
        "http://example.com:99999/",
        "http://example.com:abc/",
        "http://u:@h/",
        "nodots",
        "a:b",
        "1http://x",
    ]


def port_text(u: ParseResult) -> str:
    try:
        return str(u.port)
    except ValueError as e:
        return f"ValueError: {e}"


def split_text(s: SplitResult) -> str:
    return "|".join([s[0], s[1], s[-3], s[3], s[-1]]) + f" {len(s)}"


def parsed(url: str) -> None:
    u = urlparse(url)
    print(repr(u))
    print(u.scheme, u.netloc, u.path, u.params, u.query, u.fragment)
    print(u.hostname, port_text(u), u.username, u.password)
    print(u.geturl(), urlunparse(u), urlunparse((u.scheme, u.netloc, u.path, u.params, u.query, u.fragment)))
    s = urlsplit(url)
    print(repr(s), s.geturl(), urlunsplit(s), split_text(s))
    print(" ".join([part for part in s]))


def joined() -> None:
    base = "http://a/b/c/d;p?q"
    refs = ["g:h", "g", "./g", "g/", "/g", "//g", "?y", "g?y", "#s", "g#s", "g?y#s", ";x", "g;x", "g;x?y#s", ""]
    refs += [".", "./", "..", "../", "../g", "../..", "../../", "../../g", "../../../g", "../../../../g", "/./g"]
    refs += ["/../g", "g.", "./g.", ".g", "g..", "..g", "./../g", "./g/.", "g/./h", "g/../h", "g;x=1/./y"]
    refs += ["g;x=1/../y", "g?y/./x", "g?y/../x", "g#s/./x", "g#s/../x", "http:g", "http:", "ftp://other/x"]
    for ref in refs:
        print(repr(ref), urljoin(base, ref))
    print(urljoin("", "x"), urljoin("http://a/", ""), urljoin("mailto:a@b", "c"), urljoin("http://a/b?z#f", "#g"))
    print(urljoin("http://a/b", "c", allow_fragments=False), urljoin("http://a/b/c", "d#e", False))


def quoting() -> None:
    for text in ["abc def", "/a b/é?x=1&y=2", "", "~-._", "100%", "日本語", "a+b c", "ß/ü"]:
        print(repr(text), quote(text), quote(text, safe=""), quote(text, "/:?=&"), quote_plus(text))
    print(quote_plus("a b+c&d=é", safe="="), quote_from_bytes(b"ab\xffc d/e"), quote_from_bytes(b"ab\xffc d/e", ""))
    for text in ["abc%20def", "%e6%97%a5%e6%9c%ac%E8%AA%9E", "100%", "%zz%41", "a%2", "%C3", "%C3%28", "é%41", "%"]:
        print(repr(text), repr(unquote(text)), repr(unquote_plus(text)), unquote_to_bytes(text))
    print(repr(unquote_plus("a+b%2Bc")), repr(unquote("a+b%2Bc")), unquote_to_bytes("a%ffb%20"), unquote_to_bytes(""))


def queries() -> None:
    for qs in ["a=1&b=2&a=3", "a=&b=2", "a&b=2", "x=%7E+y&=z", "a=1;b=2", "", "a=1&&b=2&", "k=v=w&%41=%42"]:
        print(repr(qs), parse_qs(qs), parse_qsl(qs), parse_qs(qs, keep_blank_values=True), parse_qsl(qs, True))
    print(parse_qs("a=1;b=2;a=3", separator=";"), parse_qsl("a=1&b=2&c=3", max_num_fields=3))
    for qs, strict in [("a&b=2", True), ("a=1&b", True), ("a=1&b=2&c=3", False)]:
        try:
            print(parse_qsl(qs, strict_parsing=strict, max_num_fields=2))
        except ValueError as e:
            print("ValueError", e)
    try:
        print(parse_qs("a=1", separator=""))
    except ValueError as e:
        print("ValueError", e)


def encoding() -> None:
    print(urlencode({"a": "1 2", "b": "é&", "c": "x/y"}), urlencode({"a": "x y/z"}, safe="/"), urlencode({"a": "b"}))
    print(urlencode({"n": 5, "m": 2}), urlencode({"f": 1.5}), urlencode({"t": True}), urlencode({"empty": ""}))
    print(urlencode({"a": ["1", "2"], "b": ["z w"], "c": []}, doseq=True), urlencode({"a": ["1"]}, True, "~"))
    print(urlencode({"a": ["1", "2"]}), urlencode({"a": 1}, False))


def fragments() -> None:
    for url in ["http://a/b#c", "http://a/b", "http://a/b;p?q#", "#only", "x#y#z"]:
        d = urldefrag(url)
        print(repr(d), d.url, d.fragment, d.geturl(), len(d), d[0], d[-1])
    print(
        urlunsplit(("http", "x.org", "p", "q=1", "f")),
        urlunsplit(("", "", "p", "", "")),
        urlunsplit(("a", "", "b", "", "")),
    )
    print(urlunparse(("", "", "//h/x", "", "", "")), urlunparse(("https", "h", "a b", "p", "", "")))
    print(urlunparse(("mailto", "", "x@y", "", "", "")), urlunsplit(("file", "", "/etc/hosts", "", "")))


def errors() -> None:
    for url in ["http://[::1", "http://::1]/", "http://[::1]x/", "http://a[b/"]:
        try:
            print(urlsplit(url))
        except ValueError as e:
            print("ValueError", e)
    try:
        print(urlparse("http://a/")[6])  # type: ignore
    except IndexError as e:
        print("IndexError", e)
    print(urlparse("x", "http"), urlsplit("//h/p", scheme="https"), urlparse("a:b", allow_fragments=False))
    print(urlparse("http://h/p#f", allow_fragments=False), urlsplit("http://h/p?q#f", "", False))


def main() -> None:
    for url in urls():
        parsed(url)
    joined()
    quoting()
    queries()
    encoding()
    fragments()
    errors()


if __name__ == "__main__":
    main()
