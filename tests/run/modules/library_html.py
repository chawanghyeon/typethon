import html
from html import escape, unescape


def escapes() -> None:
    for text in ("", "plain", '<a href="x">it\'s & more</a>', "&amp;", "caf\u00e9 \ud55c\uae00 <b>"):
        print(escape(text))
        print(escape(text, quote=False), html.escape(text, False))
        print(unescape(escape(text)) == text)


def named() -> None:
    for text in (
        "no reference",
        "&",
        "a & b && c",
        "&lt;p&gt; &quot;x&quot; &apos;y&apos;",
        "&copy; &copy &eacute;&eacute",
        "&notit; &notin; &notin",
        "&ampamp; &amp;amp;",
        "&unknown; &unknown",
        "&NotEqualTilde; &bne; &fjlig;",
        "&CounterClockwiseContourIntegral;",
        "&abcdefghijklmnopqrstuvwxyzabcdefghijkl;",
        "&nbsp;",
        "\ud55c&hearts;\uae00&hellip;",
        "&;&#;&#x;&#xg;",
        "&lt",
        "a&ltb",
    ):
        print(ascii(unescape(text)))


def numbered() -> None:
    for text in (
        "&#65;&#66 &#067;",
        "&#x41;&#X42 &#x0000043;",
        "&#0;&#x0;&#13;&#xD;",
        "&#128;&#x99;&#129;&#159;",
        "&#xD800;&#xDFFF;&#x110000;&#99999999999999999999999999;",
        "[&#1;&#8;&#11;&#14;&#31;&#127;&#xFDD0;&#xFFFE;&#x1FFFF;]",
        "&#9;&#10;&#12;&#32;",
        "&#x1F600;&#54620;",
        "&#65a;&#x41g;",
    ):
        print(ascii(unescape(text)))


def main() -> None:
    escapes()
    named()
    numbered()


if __name__ == "__main__":
    main()
