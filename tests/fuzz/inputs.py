import gzip
import io
import random
import struct
import tarfile
import zipfile
import zlib
from functools import cache

TIMES = 4
PIECES = (
    *("\0", "\n", "\r\n", "\t", " ", "\x1f", "\x7f", "\x85", "\u2028", "é", "가", "😀", "٣", "\ufeff"),
    *("0", "1", "9", "00", "-", "+", "_", ".", ",", ":", ";", "e", "E", "x", "0x", "inf", "nan", "9223372036854775808"),
    *('"', "'", "\\", "\\u", "\\ud800", "\\x", "/", "?", "#", "%", "%4", "%zz", "&", "=", "@", "|", "*", "$", "^", "~"),
    *(
        "(",
        ")",
        "[",
        "]",
        "{",
        "}",
        "<",
        ">",
        "[[",
        "((",
        "<!--",
        "]]>",
        "&#",
        "&#x110000;",
        "&amp",
        "T",
        "Z",
        "+99:99",
    ),
)
SAMPLES: dict[str, tuple[str, ...]] = {
    "json": ('{"a": [1, 2.5, -3e2, null, true], "b": {"c": "x\\u00e9\\n"}}', '["\\ud83d\\ude00", 1E400, {}]', "[]"),
    "literal": ("{'a': [1, -2.5, None], b'x': (True,)}", "[1, 'a' 'b', \"\\u0031\\x41\"]", "{1, 2, 0x1F, 1_0}"),
    "toml": (
        '[a.b]\nc = 1\nd = [1.5, "x", 2024-01-02T03:04:05Z]\n[[e]]\nf = {g = true}\n',
        "a = '''x\ny'''\nb = \"\"\"\\\n  z\"\"\"\nc.d = 0xff\ne = inf\nf = 07:32:00\n",
    ),
    "date": ("2024-02-29", "20240229", "2024-W09-4", "0001-01-01"),
    "clock": ("23:59:59.999999", "01:02", "010203.5", "12:00+09:00", "04:05:06Z"),
    "datetime": ("2024-02-29T23:59:59.123456+09:30", "20240229T010203", "2024-W09-4 01", "9999-12-31T23:59:59Z"),
    "format": ("%Y-%m-%d %H:%M:%S|2024-02-29 23:59:59", "%d %b %y %p %I|01 Jan 24 PM 12", "%j %U %w %Y|060 08 4 2024"),
    "decimal": ("123.456", "-1E+30", "Infinity", "sNaN123", "1_000.5e-7", "0E-10"),
    "fraction": ("3/4", "-1.25e2", "10", "1_0/3"),
    "int": ("123", "-9223372036854775808", "1_000", " 42 "),
    "int_of_any_base": ("0x1F", "0b101", "0o17", "1_0", "-0xff"),
    "float": ("1.5", "-1e308", "nan", "-inf", "1_0.5_0e-3", "5e-324"),
    "uuid": ("12345678-1234-5678-1234-567812345678", "{12345678123456781234567812345678}", "urn:uuid:" + "a" * 32),
    "base64": ("aGVsbG8gd29ybGQ=", "YQ==", "YWI=", "a+/b"),
    "hex": ("00ff10", "de ad be ef", "0a"),
    "url": ("https://user:pw@example.com:8080/a/b?x=1&y=2#f", "http://[::1]:80/", "//host/path", "mailto:a@b.c"),
    "joined_url": ("http://a.b/c/d?q#f|../e/./f", "http://a/b|//c/d?e", "a/b|/c", "http://a.b/|?x=1"),
    "query": ("a=1&b=2&a=%20x+y&c", "%EA%B0%80=%zz&=&&x=", "a=1;b=2"),
    "address": ("192.168.0.1", "255.255.255.255", "0.0.0.0"),
    "long_address": ("2001:db8::1", "::ffff:1.2.3.4", "fe80::1%eth0", "::", "1:2:3:4:5:6:7:8"),
    "network": ("10.0.0.0/8", "192.168.1.0/255.255.255.0", "1.2.3.4", "0.0.0.0/0"),
    "shell": ('a \'b c\' "d \\" e" f\\ g # h', "x=1 'y'z\"w\"", "a\\\nb"),
    "rows": ('a,"b ""c""",d\r\n1,2\n', '"x\ny",,\n', "a\rb\n"),
    "options": (
        "[a]\nx = 1\ny: 2\n  more\n; c\n[b]\nz = %(w)s\nw = 3\n",
        "[DEFAULT]\nk = v\n[s]\nq\n",
        "[a]\nb = %%x\n",
    ),
    "entities": (
        "&lt;a&gt; &amp;&#65;&#x42; &notit; &euro",
        "&#0;&#128;&#xD800;&#1114112;",
        "&CounterClockwiseContourIntegral;",
    ),
    "tree": (
        '<?xml version="1.0"?><a b="c&amp;d"><e>f</e>g<h/>&#65;<!-- i --></a>',
        "<a>&#x41;<![CDATA[<z>]]><b c='&quot;'/></a>",
        '<a xmlns="u" xmlns:p="v"><p:b p:c="1"/></a>',
    ),
    "zone": ("Asia/Seoul", "America/New_York", "UTC", "Etc/GMT+5"),
    "page": (
        "<!DOCTYPE html><p class=a b='c&amp;'>x &lt; y<br/></p><!-- c --><?pi z?>",
        "<script>if (a < b) {}</script><textarea></div></textarea><a href=/x/y>&notit;&#65</a>",
    ),
    "template": ("{} {1}", "{0:>5d}|{1!r:^8}|{2:.3f}", "{{{2:08.2e}}}", "{:,} {:<4.1} {:+g}"),
    "percent": ("%d %s %f", "%05d|%-6.1r|%+.2e", "%#x%%%s%5.1f", "%i%c%G"),
    "whole": ("+08,d", "#x", "_b", "*>10", ".2f", "e", "c", "=+9"),
    "real": (".2f", "+012,.3e", "g", "%", "_>9.1", "#.0f", "-15,", "n"),
    "text": ("*^9.2", "s", "<5", ".0", "가>4s"),
    "words": ("$a ${bc} $$", "${a", "$1 $a_"),
    "pattern": ("(a|b)*c{2,3}?|ababcc", "(?P<n>\\w+)\\s(?=x)[^0-9a-f]|word xyz", "(?i:A)(?<!b)\\d{1}(b)?\\1|a1bb"),
}
SAME_AS = {"strict_base64": "base64", "unhexlify": "hex", "quoted": "query"}


def changed(rng: random.Random, text: str) -> str:
    start = rng.randint(0, len(text))
    end = min(len(text), start + rng.choice((0, 0, 1, 1, 2, 8)))
    put = rng.choice((*PIECES, "", "", text[start:end] * 2, text[: rng.randint(0, len(text))]))
    return text[:start] + put + text[end:]


def damaged(rng: random.Random, samples: tuple[str, ...]) -> str:
    text = rng.choice(samples)
    for _ in range(rng.randint(0, TIMES)):
        text = changed(rng, text)
    return text


def damaged_texts(seed: int, count: int) -> list[str]:
    rng = random.Random(seed)
    chosen = [rng.choice([*SAMPLES, *SAME_AS]) for _ in range(count)]
    return [f"{kind} {damaged(rng, SAMPLES[SAME_AS.get(kind, kind)]).encode().hex()}" for kind in chosen]


def zipped() -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr(zipfile.ZipInfo("a.txt"), b"stored")
        archive.writestr(zipfile.ZipInfo("b/c.txt"), b"deflated " * 9, zipfile.ZIP_DEFLATED)
        archive.comment = b"end"
    return out.getvalue()


def tarred(form: int) -> bytes:
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w", format=form) as archive:
        for name in ("a.txt", "long/" * 30 + "가.txt"):
            member = tarfile.TarInfo(name)
            member.size = 5
            archive.addfile(member, io.BytesIO(b"hello"))
    return out.getvalue()[:6144]


@cache
def containers() -> dict[str, tuple[bytes, ...]]:
    packed = gzip.compress(b"hello " * 20, mtime=0)
    texts = ("aé가😀".encode(), b"\xef\xbb\xbfab\xc3", b"\xf0\x9f\x98", b"\xed\xa0\x80", b"plain")
    record = struct.pack("<hIq3s?d", -1, 2, 3, b"abc", True, 0.5)
    return {
        "gzip": (packed, packed + packed, gzip.compress(b"", mtime=0)),
        "zlib": (zlib.compress(b"hello " * 20), zlib.compress(bytes(range(200)), 0)),
        "zip": (zipped(),),
        "tar": (tarred(tarfile.PAX_FORMAT), tarred(tarfile.GNU_FORMAT)),
        "record": (record,),
        "short": (b"\0" + struct.pack(">Bf2H", 1, 1.5, 3, 4),),
        "utf_8": texts,
        "replaced": texts,
        "utf_16": ("aé가😀".encode("utf-16"), "ab".encode("utf-16-be"), b"\xff\xfe\x00\xd8"),
        "cp1252": texts,
        "pieces": texts,
    }


def broken(rng: random.Random, data: bytes) -> bytes:
    for _ in range(rng.randint(0, TIMES)):
        start = rng.randint(0, len(data))
        end = min(len(data), start + rng.choice((0, 1, 1, 1, 4, 64)))
        put = rng.choice(
            (b"", rng.randbytes(1), rng.randbytes(end - start), b"\xff" * (end - start), data[start:end] * 2)
        )
        data = data[:start] + put + data[end:]
    return data


def broken_containers(seed: int, count: int) -> list[str]:
    rng = random.Random(seed)
    samples = containers()
    chosen = [rng.choice([*samples]) for _ in range(count)]
    return [f"{kind} {broken(rng, rng.choice(samples[kind])).hex()}" for kind in chosen]


def damaged_bytes(seed: int, count: int, samples: tuple[bytes, ...]) -> list[bytes]:
    rng = random.Random(seed)
    made: list[bytes] = []
    for _ in range(count):
        text = rng.choice(samples).decode("latin-1")
        for _ in range(rng.randint(1, TIMES)):
            text = changed(rng, text)
        made.append(text.encode("latin-1", "ignore") if rng.random() < 0.5 else text.encode())
    return made
