import xml.etree.ElementTree as ET

BROKEN = (
    "",
    "   \n ",
    "text",
    "<a>",
    "<a><b></a>",
    "<a/><b/>",
    "<a/>text",
    "<a b=1/>",
    "<a b='1' b='2'/>",
    "<a b='1'c='2'/>",
    "<a b='<'/>",
    "<a b/>",
    "<a>\n  &nope;</a>",
    "<a>& b</a>",
    "<a>&#0;</a>",
    "<a>&#xZ;</a>",
    "<a>&#xD800;</a>",
    "<a>&#x110000;</a>",
    "<a><?p?x?></a>",
    "<a><!",
    "<a><!x></a>",
    "<a>]]></a>",
    "<a>\x01</a>",
    "<a><!-- x -- y --></a>",
    "<a><!-- x",
    "<a><![CDATA[ x",
    "<a",
    "<a></a",
    "<1/>",
    " <?xml version='1.0'?><a/>",
    "<?xml versio='1.0'?><a/>",
    "<x:a/>",
    "<a>\r\n<b>\r\n</a>",
)


def main() -> None:
    for text in BROKEN:
        try:
            ET.fromstring(text)
        except ET.ParseError as e:
            print(f"{text!r}: {e} {e.code} {e.position}")
        else:
            print(f"{text!r}: read")
    root = ET.fromstring(b"<a><b/></a>")
    for path in ("/b", "b[0]", "b[first()]", "x:b", "//b", "b[@a=1]"):
        try:
            print(path, len(root.findall(path)))
        except SyntaxError as e:
            print(path, e)
    try:
        print(root[3].tag)
    except IndexError as e:
        print(e)


if __name__ == "__main__":
    main()
