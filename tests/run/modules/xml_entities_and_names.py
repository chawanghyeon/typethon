import xml.etree.ElementTree as ET


def shown(x: str) -> None:
    try:
        root = ET.fromstring(x)
        print(x[:70], "->", ET.tostring(root, encoding="unicode")[:90])
    except ET.ParseError as e:
        print(x[:70], "->", e, e.code)


def main() -> None:
    big = "x" * 10000
    shown('<!DOCTYPE a [<!ENTITY n "' + big + '">]><a>' + "&n;" * 900 + "</a>")
    shown('<!DOCTYPE a [<!ENTITY n "' + big + '">]><a>\n<b c="1"  d="' + "&n;" * 900 + '"/></a>')
    shown('<!DOCTYPE a [<!ENTITY n "' + big + '">]><a>' + '\n<b d="&n;"/>' * 900 + "</a>")
    shown('<!DOCTYPE a [<!ENTITY n "' + big + '">]><a>' + '\n<b d="&n;"/>' * 800 + "</a>")
    for u in (
        'xmlns:xml="u"',
        'xmlns:xmlns="u"',
        'xmlns:xmlns=""',
        'xmlns:xml=""',
        'xmlns="http://www.w3.org/2000/xmlns/"',
        'xmlns="http://www.w3.org/XML/1998/namespace"',
        'xmlns:xml="http://www.w3.org/XML/1998/namespace"',
        'xmlns:p="a}b"',
        'xmlns:xml="a}b"',
        'xmlns:p=""',
        'xmlns=""',
        'xmlns:p="u" p:x="1"',
    ):
        shown('<r>\n<a b="1" ' + u + "/></r>")
    shown('<?xml version="1.0" standalone="yes"?><!DOCTYPE a SYSTEM "x.dtd"><a b="&u;"/>')
    shown('<?xml version="1.0" standalone="yes"?><!DOCTYPE a SYSTEM "x.dtd"><a>&u;</a>')
    shown('<?xml version="1.0" standalone="yes"?><!DOCTYPE a [%p; <!ENTITY b "hi">]><a>&b;</a>')
    shown('<?xml version="1.0" standalone="no"?><!DOCTYPE a [%p; <!ENTITY b "hi">]><a>&b;</a>')
    shown('<!DOCTYPE a [<!ENTITY n "x]]>y">]><a>&n;</a>')
    shown('<!DOCTYPE a [<!ENTITY n "x]]>y">]><a b="&n;"/>')
    shown('<!DOCTYPE a [<!ENTITY n "x]]">]><a>&n;></a>')
    shown('<!DOCTYPE a [<!ENTITY n "x&#13;&#10;&#9;\t\ny">]><a b="&n;"/>')
    shown('<!DOCTYPE a [<!ENTITY n "가">]><a b="각\t&n; &#10;나&amp;"/>')
    for name in ("\ua000", "\U00010400", "\u00aa", "\u0e33", "\ub098\u0300", "a\u00b2", "\u0300"):
        shown(f"<{name}/>")
    root = ET.fromstring("<a><b i='1'><c/><b i='2'><c/></b></b><b i='3'/><d><b i='4'><c/></b></d></a>")
    for path in (
        ".//b",
        ".//b//c",
        ".//c/..",
        ".//c/../..",
        "b[1]",
        ".//b[last()]",
        "*",
        ".//*",
        "b/b/../..",
        ".//b[@i='2']/c",
        "./b",
    ):
        print(path, [e.tag + e.get("i", "") for e in root.findall(path)], len(root.findall(path)))
    print([e.get("i") for e in reversed(root.findall(".//b"))], root.findall(".//b")[1].get("i"))
    for i, e in enumerate(root.iter("b")):
        e.set("n", str(i))
    for e in root.findall("b")[1:]:
        print(e.attrib)
    n = 5000
    deep = ET.fromstring("<a>" * n + "</a>" * n)
    print(sum(1 for _ in deep.iter()), len(deep.findall(".//a")))


if __name__ == "__main__":
    main()
