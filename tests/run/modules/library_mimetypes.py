import mimetypes
import os
import sys
import tempfile
from mimetypes import MimeTypes, guess_type

NAMES = (
    "index.html",
    "photo.JPG",
    "archive.tar.gz",
    "archive.tgz",
    "backup.TAZ",
    "data.csv.bz2",
    "old.txt.Z",
    "old.txt.z",
    "notes",
    ".profile",
    "..hidden",
    "...a.txt",
    "folder.d/readme",
    "folder.d/.json",
    "folder/file.",
    "a.unknown-extension",
    "module.py",
    "",
)
URLS = (
    "http://example.com/a/b.html",
    "https://example.com/pic.png?size=2#top",
    "HTTP://example.com/pic.png;version=1",
    "https://example.com/a;b/c.css;d=1;e",
    "https://example.com.txt",
    "ftp://host/file.zip;type=i",
    "mailto:someone@example.com",
    "c:/temp/readme.txt",
    "page.html?query",
    "  https://example.com/x.js",
    "https://exam\nple.com/y.x\tml",
    "file:///tmp/song.mp3",
    "gopher:a;b.html",
    "//host/x.gif",
    "1a:x.gif",
    "https:x.svg",
)
DATA_URLS = (
    "data:text/html,<b>hi</b>",
    "data:image/png;base64,iVBORw0KGgo=",
    "data:,plain",
    "data:;base64,cGxhaW4=",
    "data:charset=utf-8,x",
    "DATA:Text/HTML,x",
    "data:text/html",
)


def show_guesses() -> None:
    for name in NAMES:
        print(repr(name), guess_type(name))
    for url in URLS:
        print(repr(url), mimetypes.guess_type(url))
    for url in DATA_URLS:
        print(url, guess_type(url))
    for name in ("photo.webp", "track.mid", "photo.xul", "doc.rtf"):
        print(name, guess_type(name), guess_type(name, False), guess_type(name, strict=False))
    kind, encoding = guess_type("report.pdf.gz")
    if kind is not None and encoding is not None:
        print(kind.upper(), encoding.upper())
    try:
        print(guess_type("http://[::1/a.txt"))
    except ValueError as error:
        print(type(error).__name__, error)


def show_extensions() -> None:
    for kind in ("text/html", "TEXT/PLAIN", "image/jpeg", "application/octet-stream", "no/such", "image/jpg", ""):
        print(kind, mimetypes.guess_extension(kind), mimetypes.guess_all_extensions(kind))
        print(mimetypes.guess_extension(kind, False), mimetypes.guess_all_extensions(kind, strict=False))


def show_added() -> None:
    mimetypes.add_type("text/x-typethon", ".ty")
    mimetypes.add_type("text/x-typethon", ".typed")
    mimetypes.add_type("text/x-typethon", ".ty")
    mimetypes.add_type("text/x-common", ".ty-common", strict=False)
    print(guess_type("main.ty"), guess_type("main.TY.gz"), mimetypes.guess_all_extensions("text/x-typethon"))
    print(guess_type("a.ty-common"), guess_type("a.ty-common", False))
    print(mimetypes.guess_extension("text/x-common"), mimetypes.guess_extension("text/x-common", False))
    mimetypes.add_type("text/x-other", ".ty")
    print(guess_type("main.ty"), mimetypes.guess_all_extensions("text/x-typethon"))


def show_database() -> None:
    types = MimeTypes()
    print(types.guess_type("main.ty"), types.guess_type("a.tar.xz"), types.guess_type("https://x/y.json"))
    print(types.guess_all_extensions("image/jpeg"), types.guess_extension("audio/basic"))
    print(types.guess_extension("no/such"), types.suffix_map[".tgz"], sorted(types.encodings_map))
    types.add_type("text/x-own", ".own")
    print(types.guess_type("a.own"), guess_type("a.own"))
    if sys.version_info >= (3, 13):
        print(types.guess_file_type("https://example.com/a.png?b.txt"), types.guess_file_type("a.own.br"))
        print(mimetypes.guess_file_type("a.pict", strict=False), mimetypes.guess_file_type("data:text/html,x"))


def show_read() -> None:
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "mime.types")
        with open(path, "w", encoding="utf-8") as fp:
            fp.write("# a comment\n\n")
            fp.write("text/x-first\t\tfirst one # last\n")
            fp.write("text/x-empty\n  text/x-second   second #third\n")
            fp.write("text/x-html html")
        types = MimeTypes()
        types.read(path)
        print([types.guess_type(f"a.{ext}")[0] for ext in ("first", "one", "last", "second", "third", "html")])
        print(types.guess_all_extensions("text/x-first"), types.guess_all_extensions("text/html"))
        common = MimeTypes([path], False)
        print(common.guess_type("a.first"), common.guess_type("a.first", False), common.guess_type("a.html", False))
        try:
            types.read(os.path.join(folder, "missing"))
        except FileNotFoundError as error:
            print(type(error).__name__, error.strerror)


def main() -> None:
    show_guesses()
    show_extensions()
    show_added()
    show_database()
    show_read()


if __name__ == "__main__":
    main()
