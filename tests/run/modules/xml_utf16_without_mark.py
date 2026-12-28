import xml.etree.ElementTree as ET


def tried(data: bytes) -> None:
    try:
        root = ET.fromstring(data)
        print(root.tag, root.text)
    except ET.ParseError as e:
        print("ParseError", e)


def wide(text: str, first: bool) -> bytes:
    out: list[bytes] = []
    for ch in text:
        letter = ch.encode("ascii")
        out.append(b"\x00" + letter if first else letter + b"\x00")
    return b"".join(out)


def main() -> None:
    tried(b"\xff\xfe" + wide("<a>marked</a>", False))
    tried(b"\xfe\xff" + wide("<a>marked</a>", True))
    tried(wide("<a>little</a>", False))
    tried(wide("<a>big</a>", True))
    tried(wide('<?xml version="1.0" encoding="utf-16"?><a>named</a>', False))


if __name__ == "__main__":
    main()
