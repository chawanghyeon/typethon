import xml.etree.ElementTree as ET


def main() -> None:
    for _, element in ET.iterparse("big.xml"):
        print(element.tag)
    print(ET.QName("urn:x", "a"))


if __name__ == "__main__":
    main()
