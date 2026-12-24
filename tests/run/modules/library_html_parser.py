from html.parser import HTMLParser
from typing import Self

from typethon import inout

PAGE = """<!DOCTYPE html>
<html lang="en">
<head><title>Fish &amp; Chips</title>
<script type="text/javascript">if (a < b && c > d) { x = "<p>"; }</script>
</head>
<body>
<!-- a comment -->
<p class='big "red"' hidden data-n = 5>Caf&eacute; &#8364;9 &lt;now&gt;</p>
<img src=a.png alt=""/><br/><BR>
<a href="/s?a=1&amp;b=2" HREF='x'
   title="two
lines">link</a >
<?php echo 1 ?><![CDATA[x < y]]>
</ odd></>1 < 2
\ud55c\uae00 <b/c="d"e>text</b x="1">
</body>
</html>
"""


class Events(HTMLParser):
    def handle_starttag(self: inout[Self], tag: str, attrs: list[tuple[str, str | None]]) -> None:
        print("start", self.getpos(), tag, attrs)

    def handle_endtag(self: inout[Self], tag: str) -> None:
        print("end", self.getpos(), tag)

    def handle_data(self: inout[Self], data: str) -> None:
        print("data", self.getpos(), repr(data))

    def handle_comment(self: inout[Self], data: str) -> None:
        print("comment", self.getpos(), repr(data))

    def handle_decl(self: inout[Self], decl: str) -> None:
        print("decl", self.getpos(), repr(decl))

    def handle_pi(self: inout[Self], data: str) -> None:
        print("pi", self.getpos(), repr(data))

    def unknown_decl(self: inout[Self], data: str) -> None:
        print("unknown", self.getpos(), repr(data))

    def handle_charref(self: inout[Self], name: str) -> None:
        print("charref", self.getpos(), name)

    def handle_entityref(self: inout[Self], name: str) -> None:
        print("entityref", self.getpos(), name)


class Links(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.links: list[str] = []
        self.texts: list[str] = []
        self.closed: list[str] = []
        self.depth: int = 0

    def handle_starttag(self: inout[Self], tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.depth += 1
        for name, value in attrs:
            if tag == "a" and name == "href" and value is not None:
                self.links.append(value)

    def handle_startendtag(self: inout[Self], tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.closed.append(f"{tag} {len(attrs)} {self.get_starttag_text()}")

    def handle_endtag(self: inout[Self], tag: str) -> None:
        self.depth -= 1

    def handle_data(self: inout[Self], data: str) -> None:
        if data.strip():
            self.texts.append(data.strip())


def whole_page() -> None:
    parser = Events()
    parser.feed(PAGE)
    parser.close()
    print(parser.getpos(), parser.convert_charrefs, parser.lasttag, repr(parser.rawdata))


def kept_references() -> None:
    parser = Events(convert_charrefs=False)
    parser.feed('a &lt; b &#62;&#x3E; &nbsp c & d <i title="&quot;q&quot;">x&amp;y</i>\n&copy;\n')
    parser.close()
    print(parser.getpos(), parser.convert_charrefs)


def pieces() -> None:
    parser = Links()
    for piece in ("<p>one <a hre", 'f="/first">first</a> &am', "p; two <a href=/second>second</a>", "<hr/> tail &amp"):
        parser.feed(piece)
    print(parser.links, parser.closed, parser.depth, parser.texts[:-1])
    print(repr(parser.rawdata), repr(parser.get_starttag_text()))
    parser.close()
    print(parser.texts[-1], repr(parser.rawdata), parser.getpos())
    parser.reset()
    print(parser.getpos(), parser.lasttag, repr(parser.rawdata), len(parser.links))
    parser.feed("<a href='/third'>third</a><img src=x />")
    parser.close()
    print(parser.links, parser.closed, parser.depth)


def raw_text() -> None:
    parser = Events()
    parser.feed("<style>a > b { }</STYLE ><script>")
    print(parser.cdata_elem, parser.lasttag)
    parser.feed("1 </scripts> 2")
    parser.feed(" 3</script>&gt;<p>")
    print(parser.cdata_elem)
    parser.set_cdata_mode("CODE")
    print(parser.cdata_elem)
    parser.clear_cdata_mode()
    print(parser.cdata_elem)
    parser.close()


def silent() -> None:
    parser = HTMLParser()
    parser.feed("<p class=x>nothing\nis shown</p>")
    parser.close()
    print(parser.getpos(), parser.get_starttag_text())


def main() -> None:
    whole_page()
    kept_references()
    pieces()
    raw_text()
    silent()


if __name__ == "__main__":
    main()
