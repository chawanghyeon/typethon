import xml.etree.ElementTree as ET

MARK = b"\xef\xbb\xbf"


def main() -> None:
    for encoding in [b"", b"utf-8", b"UTF-8", b"iso-8859-1", b"us-ascii", b"cp1252"]:
        head = b"" if encoding == b"" else b'<?xml version="1.0" encoding="' + encoding + b'"?>'
        for mark in [b"", MARK]:
            for body in [b"<a>&</a>", b"<a><b></a>", b"\n<a>&</a>", b"<a>\xc3\xa9</a>", MARK + b"<a/>"]:
                try:
                    root = ET.fromstring(mark + head + body)
                    print(ascii(root.text))
                except ET.ParseError as e:
                    print(e)


if __name__ == "__main__":
    main()
