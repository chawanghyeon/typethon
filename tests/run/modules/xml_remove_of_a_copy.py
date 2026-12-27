import copy
import xml.etree.ElementTree as ET


def main() -> None:
    root = ET.fromstring("<list><a>1</a><b>2</b></list>")
    twin = copy.deepcopy(root)
    try:
        root.remove(twin[0])
        print("removed")
    except ValueError as e:
        print("ValueError", e)
    print(len(root), ET.tostring(root, encoding="unicode"))
    part = twin.find("b")
    assert part is not None
    alone = copy.deepcopy(part)
    try:
        twin.remove(alone)
        print("removed")
    except ValueError as e:
        print("ValueError", e)
    kept = [copy.deepcopy(child) for child in twin]
    print(len(kept), kept[0].tag, kept[1].tag)
    print(len(twin), ET.tostring(twin, encoding="unicode"))


if __name__ == "__main__":
    main()
