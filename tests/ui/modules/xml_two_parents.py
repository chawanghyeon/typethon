import xml.etree.ElementTree as ET


def main() -> None:
    shared = ET.Element("shared")
    first, second = ET.Element("first"), ET.Element("second")
    first.append(shared)
    second.append(shared)
    print(len(first), len(second))


if __name__ == "__main__":
    main()
