from typing import NamedTuple
from urllib.parse import parse_qs, parse_qsl, quote, unquote, unquote_to_bytes, urlencode, urljoin, urlsplit


class P(NamedTuple):
    a: int
    b: str


def main() -> None:
    print(urlencode({"k": ("1", 2)}, doseq=True))
    print(urlencode({"k": ("1", 2)}), urlencode({"k": {"a": 1}}, True))
    print(urlencode({"é": "ü"}, encoding="latin-1"), urlencode({"é": "ü"}, encoding="ascii", errors="replace"))
    print(urlencode({"p": P(1, "x")}), urlencode({"p": None, "q": True}))
    print(parse_qs("a=1&a=2&b=&c", keep_blank_values=True), parse_qsl("a=%E9", encoding="latin-1"))
    print(quote("a/b c~é"), quote("a/b", safe=""), unquote("%zz%41é%C3%A9%C3"), unquote_to_bytes("%41%ff"))
    for url in ("../x", "//h/q", "?z", "#f", "", "g;x=1/../y", "http:g", "/./g", "../../../g"):
        print(url, urljoin("http://a/b/c/d;p?q", url))
    parts = urlsplit("HTTP://u:p@[::1]:80/a?b#c")
    print(parts, parts.hostname, parts.port, parts.username, parts.password, parts.geturl())
    for bad in ("http://h:x/", "http://h:99999/", "http://h:-1"):
        try:
            print(urlsplit(bad).port)
        except ValueError as error:
            print(error)
    for key, value in parse_qs("x=1;y=2", separator=";").items():
        print(key, value)


if __name__ == "__main__":
    main()
