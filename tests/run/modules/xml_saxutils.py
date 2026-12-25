from xml.sax import saxutils
from xml.sax.saxutils import escape, quoteattr, unescape


def main() -> None:
    print(escape("a < b & c > d"), escape('say "hi"', {'"': "&quot;"}))
    print(unescape("a &lt; b &amp;amp; c &gt; d"), unescape("&quot;x&quot;", {"&quot;": '"'}))
    print(quoteattr("plain"), quoteattr('a "b"'), quoteattr("a \"b\" 'c'"), quoteattr("x\ny\tz\r"))
    print(quoteattr("a|b", {"|": "&#124;"}), saxutils.escape("&"))
    print(f"<a href={quoteattr('?a=1&b=2')}>{escape('1 < 2')}</a>")


if __name__ == "__main__":
    main()
