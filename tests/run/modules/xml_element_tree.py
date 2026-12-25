import copy
import xml.etree.ElementTree as ET
from typing import Self

from typethon import inout

SHOP = """<?xml version="1.0"?>
<!DOCTYPE shop [<!ENTITY owner "Ann &#8211; co">]>
<shop name="corner" xmlns:x="urn:x">
  <!-- the first shelf -->
  <shelf id="1"><item sku="a1" price="3">Tea &amp; milk</item><item sku="a2">Bread</item></shelf>
  <shelf id="2"><item sku="b1" price="5"><![CDATA[1 < 2]]></item>after<x:item x:kind="odd"/></shelf>
  <note>&owner;&#233;</note>
</shop>
"""


class Store:
    def __init__(self, text: str) -> None:
        self.root: ET.Element = ET.fromstring(text)

    def names(self) -> list[str]:
        return [item.text for item in self.root.iter("item") if item.text is not None]

    def reprice(self: inout[Self], amount: int) -> None:
        for item in self.root.iter("item"):
            item.set("price", str(int(item.get("price", "0")) + amount))


def paths(root: ET.Element) -> None:
    for path in (
        "shelf",
        "shelf/item",
        ".//item",
        "*",
        "shelf[@id='2']/item",
        ".//item[@price]",
        "shelf[2]/*",
        "shelf[last()]",
        "shelf[last()-1]/item[2]",
        ".//item[.='Bread']",
        "shelf[item='Bread']",
        ".//item/..",
        "{urn:x}item",
        ".//{urn:x}item",
        ".//{*}item",
        ".//{urn:x}*",
        ".//item[@price!='3']",
    ):
        print(path, [(e.tag, e.get("id") or e.get("sku")) for e in root.findall(path)])
    print(len(root.findall("shelf")), root.findall("shelf")[1].get("id"))
    print([e.tag for e in root.iterfind(".//x:item", {"x": "urn:x"})])


def build() -> ET.Element:
    root = ET.Element("list", {"b": "1"}, a="2")
    for i in range(3):
        row = ET.SubElement(root, "row", n=str(i))
        ET.SubElement(row, "v").text = f"value {i}"
        row.tail = "\n"
    root.append(ET.Element("last"))
    root.insert(0, ET.Comment("made here"))
    root[1].set("n", "first")
    return root


def edit() -> None:
    root = build()
    print(len(root), root[-1].tag, root.attrib, root.keys(), root.items())
    print(list(root.itertext()), ET.tostring(root, method="text"))
    for row in root.findall("row"):
        if row.get("n") == "1":
            root.remove(row)
    extra = copy.deepcopy(root[1])
    extra.attrib["n"] = "copy"
    root.extend([extra, ET.Element("end")])
    del root[0]
    for i, row in enumerate(root.iter("row")):
        print(i, row.attrib)
    print(ET.tostring(root))
    for child in list(root):
        if child.tag != "row":
            root.remove(child)
    print([child.tag for child in root], "".join(root.itertext()).split())
    root.clear()
    print(ET.tostring(root, encoding="unicode"))


def main() -> None:
    store = Store(SHOP)
    print(store.names())
    store.reprice(2)
    print([item.get("price") for item in store.root.iter("item")])
    root = store.root
    print(root.tag, root.attrib, [child.tag for child in root])
    print(root.findtext("note"), root.findtext("none"), root.findtext("none", "?"), repr(root.findtext("shelf")))
    shelf = root.find("shelf[@id='2']")
    assert shelf is not None
    print(len(shelf), shelf[0].text, shelf[0].tail, shelf[1].attrib)
    first = next(root.iter("item"), None)
    if first is not None:
        print(first.text, first.get("missing"))
    paths(root)
    edit()


if __name__ == "__main__":
    main()
