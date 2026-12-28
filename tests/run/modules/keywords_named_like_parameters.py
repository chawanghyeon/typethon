import xml.etree.ElementTree as ET
from string import Template


def main() -> None:
    text = Template("uses $mapping and $other")
    print(text.substitute(mapping="a table", other="a list"))
    print(text.safe_substitute(mapping="a table"))
    print(text.substitute({"mapping": "one", "other": "two"}, mapping="three"))
    values = {"mapping": "x", "other": "y"}
    print(text.substitute(**values), text.safe_substitute(**values))
    root = ET.Element("list", tag="named", kind="k")
    ET.SubElement(root, "item", parent="list", tag="t", attrib={"a": "1"})
    print(root.tag, root.get("tag"), ET.tostring(root, encoding="unicode"))


if __name__ == "__main__":
    main()
