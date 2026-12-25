import keyword
import logging
import re
import struct
import xml.etree.ElementTree as ET

from typethon import inout

PATTERNS: dict[str, str] = {
    r"git@(.+?):(.+?)(\.git)?": r"https://\1/\2",
    r"ssh://(?P<host>[^/]+)/(?P<path>.+)": r"https://\g<host>/\g<path>\3",
}

logger = logging.getLogger("small")


def field_name(name: str) -> str:
    return name + "_" if keyword.iskeyword(name) else name


def repo_url(url: str) -> str:
    for pattern, template in PATTERNS.items():
        match = re.fullmatch(pattern, url)
        if match:
            return match.expand(template)
    return "none"


def stamp(header: inout[bytearray], frames: int) -> None:
    struct.pack_into("<HI", header, 2, 7, frames)


def add_child(parent: inout[ET.Element], tag: str, text: str) -> None:
    child = parent.makeelement(tag, {"lang": "en"})
    child.text = text
    parent.append(child)


def level_of(name: str) -> int:
    level = getattr(logging, name.upper(), None)
    if not isinstance(level, int):
        raise ValueError(f"Invalid log level: {name}")
    return level


def main() -> None:
    print(field_name("class"), field_name("kind"), len(keyword.kwlist))
    print(repo_url("git@example.org:me/tool.git"), repo_url("ftp://x"))
    try:
        print(repo_url("ssh://example.org/me/tool"))
    except re.error as e:
        print(e)
    literal = re.search(r"(\w+) (\w+)?", "one ")
    if literal is not None:
        print(literal.expand(r"\1[\2]\n") == "one[]\n")
    header = bytearray(b"\xff" * 9)
    stamp(header, 258)
    print(header)
    try:
        struct.pack_into("<I", header, 7, 1)
    except struct.error as e:
        print(e)
    try:
        struct.pack_into("<I", header, -2, 1)
    except struct.error as e:
        print(e)
    try:
        struct.pack_into("<I", header, -20, 1)
    except struct.error as e:
        print(e)
    feed = ET.Element("feed")
    add_child(feed, "title", "news")
    print(ET.tostring(feed, encoding="unicode"))
    print(level_of("warning"))
    try:
        level_of("loud")
    except ValueError as e:
        print(e)
        logger.setLevel(level_of("critical"))
        logger.error("hidden", exc_info=e)


if __name__ == "__main__":
    main()
