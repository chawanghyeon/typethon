import copy
import xml.etree.ElementTree as ET
from xml.etree import ElementTree
from xml.sax import saxutils


def clear(element: ET.Element) -> None:
    element.text = None


def shouted(element: ET.Element) -> str:
    if element.text is None:
        return "nothing"
    return element.text.upper()


def first_line(element: ET.Element) -> str:
    if element.text and element.tail:
        return element.text + "|" + element.tail
    return element.text or "no text"


def cut(element: ET.Element, other: ET.Element) -> str:
    if element.text is not None:
        other.text = None
        kept = element.text
        return "gone" if kept is None else kept
    return "none"


def main() -> None:
    root = ET.fromstring("<list><a>one</a> tail<b/><c x='1'>three</c></list>")
    print([shouted(one) for one in root], [first_line(one) for one in root])
    print([one.text for one in root if one.text is not None])
    print([len(one.text) for one in root if one.text])
    first = root[0]
    print(cut(first, root[2]), cut(first, first))
    if root.text is None:
        root.text = "start"
        print(root.text)
    clear(root)
    print(root.text, ElementTree.tostring(root, encoding="unicode"))
    twin = copy.deepcopy(root)
    twin[1].set("k", "a & <b>")
    twin[1].tail = "after"
    print(ET.tostring(twin), ET.tostring(root))
    print(root.findtext("c", "other"), root.findtext("d", "other"), root.findtext("d"))
    print(root.findtext("d", default=3), saxutils.quoteattr("it's <"), saxutils.unescape("&lt;&amp;"))
    deep = ET.Element("top")
    here = deep
    for _ in range(300):
        here = ET.SubElement(here, "in")
    here.text = "end"
    print(len(ET.tostring(deep)), len(list(deep.iter())), "".join(deep.itertext()))
    try:
        ET.fromstring("<a><b></a>")
    except ET.ParseError as e:
        print(e, e.code, e.position)


if __name__ == "__main__":
    main()
