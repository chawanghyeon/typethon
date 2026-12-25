import xml.etree.ElementTree as ET


def main() -> None:
    root = ET.fromstring("<a><b><c/></b></a>")
    for c in root.find("b").findall("c"):
        print(c.tag)
    print([c.tag for c in ET.fromstring("<a/>").iter()])


if __name__ == "__main__":
    main()
