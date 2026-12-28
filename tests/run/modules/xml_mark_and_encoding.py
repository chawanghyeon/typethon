import xml.etree.ElementTree as ET

MARK = b"\xef\xbb\xbf"


def tried(data: bytes) -> None:
    try:
        root = ET.fromstring(data)
        text = root.text
        assert text is not None
        print(len(text), ascii(text))
    except ET.ParseError as e:
        print("ParseError", e)


def main() -> None:
    tried(MARK + b"<a>\xc3\xa9</a>")
    tried(MARK + b'<?xml version="1.0" encoding="utf-8"?><a>\xc3\xa9</a>')
    tried(MARK + b'<?xml version="1.0" encoding="iso-8859-1"?><a>\xc3\xa9</a>')
    tried(b'<?xml version="1.0" encoding="iso-8859-1"?><a>\xc3\xa9</a>')


if __name__ == "__main__":
    main()
