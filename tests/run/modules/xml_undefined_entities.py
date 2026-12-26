import xml.etree.ElementTree as ET


def shown(x: str) -> None:
    try:
        print(ET.tostring(ET.fromstring(x), encoding="unicode")[:90])
    except ET.ParseError as e:
        print(x[:90], "->", e, e.code)


def main() -> None:
    d = '<!DOCTYPE a [<!ENTITY u SYSTEM "x"><!NOTATION n SYSTEM "y"><!ENTITY v SYSTEM "x" NDATA n>]>'
    for part in ("&w;", "&u;", "&v;", "&#1;", "&#xFFFFFFFFFFFFF;", "&#0;"):
        for lead in ("", d, "<!DOCTYPE a>", '<?xml version="1.0" standalone="yes"?>', '<!DOCTYPE a SYSTEM "e">'):
            shown(f'{lead}<a>\n<c  b="x" d="{part}"/></a>')
            shown(f"{lead}<a>\n x{part}</a>")


if __name__ == "__main__":
    main()
