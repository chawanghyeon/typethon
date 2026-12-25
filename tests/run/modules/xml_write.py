import io
import os
import tempfile
from xml.etree import ElementTree
from xml.etree.ElementTree import Element, SubElement, indent, tostring


def feed() -> Element:
    root = Element("{http://www.w3.org/1999/xhtml}html")
    body = SubElement(root, "{urn:one}body", {"{urn:two}x": 'a "b" <c>\n'})
    body.text = "1 < 2 & caf\u00e9"
    SubElement(body, "br")
    SubElement(body, "script").text = "a < b"
    return root


def main() -> None:
    root = feed()
    print(tostring(root))
    print(tostring(root, encoding="unicode"))
    print(tostring(root, "utf-8"))
    print(tostring(root, encoding="latin-1", short_empty_elements=False))
    print(tostring(root, encoding="unicode", method="html"))
    print(tostring(root, encoding="unicode", method="text"))
    print(tostring(root, encoding="utf-8", xml_declaration=True))
    ElementTree.register_namespace("one", "urn:one")
    ElementTree.dump(root)
    indent(root)
    print(tostring(root, encoding="unicode"))
    indent(root, space="\t")
    tree = ElementTree.ElementTree(root)
    out = io.BytesIO()
    tree.write(out, encoding="utf-8", xml_declaration=True)
    print(out.getvalue())
    text = io.StringIO()
    tree.write(text, encoding="unicode")
    print(text.getvalue())
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "out.xml")
        tree.write(path)
        with open(path, "rb") as file:
            print(file.read())
        again = ElementTree.parse(path)
        print(again.getroot().tag, [e.tag for e in again.iter()])
        with open(path, "rb") as file:
            held = ElementTree.parse(file)
        for e in held.iter("br"):
            e.text = "x"
        print(held.findtext(".//br"))
        try:
            ElementTree.parse(os.path.join(folder, "none.xml"))
        except FileNotFoundError as e:
            print(type(e).__name__)
    try:
        ElementTree.register_namespace("ns1", "urn:three")
    except ValueError as e:
        print(e)


if __name__ == "__main__":
    main()
