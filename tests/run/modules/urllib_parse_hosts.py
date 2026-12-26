from urllib.parse import urljoin, urlparse, urlsplit


def shown(url: str) -> None:
    try:
        parts = urlsplit(url)
        print(ascii(parts.netloc), parts.port)
    except ValueError as e:
        print(ascii(e))


def main() -> None:
    for letter in "\u2047\u2100\u2106\u2a74\ufe13\ufe55\ufe5f\ufe6b\uff03\uff0f\uff1a\uff1f\uff20\uff21\uac00\u00e9":
        shown(f"http://a{letter}b.com/x")
        shown(f"http://b.com/{letter}")
    for port in ("0", "65535", "65536", "99999999999999999999", "000000000000000000000080", "", "8a", "\u0661"):
        shown(f"http://a:{port}/")
    try:
        print(urlparse("//a\uff0fb/").netloc)
    except ValueError as e:
        print(ascii(e))
    try:
        print(urljoin("http://x/", "//a\uff0fb/"))
    except ValueError as e:
        print(ascii(e))


if __name__ == "__main__":
    main()
