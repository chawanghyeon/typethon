import xml.etree.ElementTree as ET

VERSIONS = (
    "1.0",
    "1.1",
    "2.0",
    "1.",
    "1.a",
    "",
    "Z.0",
    "1.00",
    "1 .0",
    "a",
    "-",
    "1.0 ",
    "0",
    "_",
    "é",
    "1:2",
    "'",
    ".",
)
DOCS = (
    '<!DOCTYPE a [<!ENTITY x" "\ufeff>]><a/>',
    '<!DOCTYPE a [<!ENTITY x"y">]><a>&x;</a>',
    '<!DOCTYPE a [<!ENTITY x "y"z>]><a/>',
    '<!DOCTYPE a [<!ENTITY x "y">\x01]><a/>',
    "<!DOCTYPE a [foo]><a/>",
    "<!DOCTYPE a [<!FOO x>]><a/>",
    "<!DOCTYPE a [<!ELEMENT>]><a/>",
    "<!DOCTYPE a [<!ELEMENT a ANY>]><a/>",
    "<!DOCTYPE a [%p;]><a/>",
    "<!DOCTYPE 1a><a/>",
    "<!DOCTYPE a b><a/>",
    "<!DOCTYPE a SYSTEM><a/>",
    '<!DOCTYPE a [<!ENTITY 1 "y">]><a/>',
    "<!DOCTYPE a [<!ENTITY x y>]><a/>",
    "<!DOCTYPE a [<!ELEMENT a (b,c|d)>]><a/>",
    '<!DOCTYPE a [<!ENTITY x "&y">]><a/>',
    '<!DOCTYPE a [<!ENTITY x "&#0;">]><a/>',
    '<!DOCTYPE a [<!ENTITY x "%y;">]><a/>',
    '<!DOCTYPE a [<!ENTITY x "1"><!ENTITY x "2">]><a>&x;</a>',
    "<!DOCTYPE a [<?xml v?>]><a/>",
    "<!DOCTYPE a [<!-- a -- b -->]><a/>",
    '<!DOCTYPE a [ <!NOTATION n SYSTEM "x"> ]><a/>',
    "<!DOCTYPE a [ <!NOTATION n> ]><a/>",
    '<!DOCTYPE a [<!ENTITY x SYSTEM "f">]><a>&x;</a>',
    "<!DOCTYPE a []]><a/>",
    '<!DOCTYPE a [<!ENTITY x "y">] z><a/>',
    "<!DOCTYPE a[]><a/>",
    "<!DOCTYPE a []><!DOCTYPE a []><a/>",
    "<!DOCTYPE><a/>",
    "<!DOCTYPEa><a/>",
    "<!DOCTYPE a [<!ENTITY>]><a/>",
    "<!DOCTYPE a [<!ENTITY x>]><a/>",
    '<!DOCTYPE a PUBLIC "x"><a/>',
    '<!DOCTYPE a PUBLIC "x" "y"><a/>',
    '<!DOCTYPE a PUBLIC "{" "y"><a/>',
    '<!DOCTYPE a [<!ENTITY % p "x">]><a/>',
    '<!DOCTYPE a [<!ENTITY %p "x">]><a/>',
    '<!DOCTYPE a [<!ENTITY x "a\ufffeb">]><a/>',
    "<!DOCTYPE a [<!ENTITY x 'a\"b'>]><a>&x;</a>",
    "<!DOCTYPE a [<!ELEMENT a (b|c)*>]><a/>",
    "<!DOCTYPE a [<!ELEMENT a (b,(c|d)+,e?)>]><a/>",
    "<!DOCTYPE a [<!ELEMENT a (b,(c,d|e)>]><a/>",
    "<!DOCTYPE a [<!ELEMENT a (#PCDATA)>]><a/>",
    "<!DOCTYPE a [<!ELEMENT a (#PCDATA|b)*>]><a/>",
    "<!DOCTYPE a [<!ELEMENT a (#PCDATA|b)>]><a/>",
    '<!DOCTYPE a [<!ENTITY x SYSTEM "f" NDATA n>]><a>&x;</a>',
    '<!DOCTYPE a [<!ENTITY x SYSTEM "f">]><a b="&x;"/>',
    '<!DOCTYPE a [<!ENTITY x SYSTEM "f">]><a>&y;</a>',
    '<!DOCTYPE a [<!ENTITY x "100% y">]><a/>',
    '<!DOCTYPE a [<!ENTITY x "%a b">]><a/>',
    '<!DOCTYPE a [<!ENTITY x "a%">]><a/>',
    "%p;<a/>",
    "<!FOO x><a/>",
    "<a/><!DOCTYPE a>",
    "<a/>x y",
    '<a/>"q"',
    "<a/>&amp;",
    '<a/><?xml version="1.0"?>',
    ' <?xml version="1.0"?><a/>',
    '<!DOCTYPE a [%p;<!ENTITY x "y">]><a>&x;</a>',
    '<!DOCTYPE a [<!ENTITY name "v">]><a>&name;</a>',
    '<!DOCTYPE a [<!ENTITY SYSTEM "v">]><a>&SYSTEM;</a>',
    '<!DOCTYPE a:b [<!ENTITY c:d "v">]><a/>',
    "<!DOCTYPE a [<!ENTITY",
    "<!DOCTYPE a [<!ENTITY x",
    '<!DOCTYPE a [<!ENTITY x "',
    '<!DOCTYPE a [<!ENTITY x "a"',
    "<!DOCTYPE a [ ]",
    "<!DOCTYPE a [ ]]",
    "<!DOC",
    '<!DOCTYPE a [<!ENTITY % p "x%y;">]><a/>',
    "<![CDATA[x]]><a/>",
    "<a/>]]>",
    '<!DOCTYPE a [<!ENTITY amp "x">]><a>&amp;</a>',
    "<!DOCTYPE a [ ]  ><a/>",
)


def read(text: str) -> str:
    try:
        return repr(ET.tostring(ET.fromstring(text)))
    except (ET.ParseError, NotImplementedError) as e:
        return str(e)


def main() -> None:
    for v in VERSIONS:
        print(repr(v), read('<?xml version="' + v + '"?><a/>'))
    for d in DOCS:
        print(ascii(d), read(d))


if __name__ == "__main__":
    main()
