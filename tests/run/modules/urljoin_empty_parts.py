from urllib.parse import urldefrag, urljoin, urlunsplit

BASES = (
    "http://a/b/c?q#f",
    "http:b/c",
    "http:/b/c",
    "http:?q",
    "//h/p",
    "mailto:x",
    "a/b?",
    "http://h#",
    "",
    "x:y//z",
    "http:////a/b",
)
GIVEN = (
    "//c/d#",
    "d?",
    "?",
    "#",
    "?#",
    "../e",
    "/e",
    "//",
    "//?x",
    ";p",
    "?y;z",
    "g:h",
    "http:e",
    "http:",
    "a;b/c;d",
    "..",
    "//h",
    "",
)


def main() -> None:
    for base in BASES:
        print(base, [urljoin(base, url) for url in GIVEN])
        print([urljoin(base, url, allow_fragments=False) for url in GIVEN])
    print([urldefrag(base + end) for base in BASES for end in ("#", "?#x", "#a#b")])
    for scheme in ("http", "x", ""):
        print([urlunsplit((scheme, host, path, "", "")) for host in ("", "h") for path in ("", "a", "/a", "//a")])


if __name__ == "__main__":
    main()
