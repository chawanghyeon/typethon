import xml.etree.ElementTree as ET


def main() -> None:
    root = ET.fromstring("<a/>", None)
    print(root.tag)


if __name__ == "__main__":
    main()
