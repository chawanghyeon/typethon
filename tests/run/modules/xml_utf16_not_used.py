import xml.etree.ElementTree as ET


def tried(data: bytes) -> None:
    try:
        root = ET.fromstring(data)
        print(root.tag, root.text)
    except ET.ParseError as e:
        print("ParseError", e, e.position)


def main() -> None:
    tried(b'<?xml version="1.0" encoding="utf-8"?><a>hi</a>')
    tried(b'<?xml version="1.0" encoding="utf-16"?><a>hi</a>')
    tried(b'<?xml version="1.0" encoding="UTF-16"?><a>hi!</a>')


if __name__ == "__main__":
    main()
