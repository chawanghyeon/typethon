import os.path
import xml.sax.saxutils


def text() -> str:
    return xml.sax.saxutils.escape(os.path.join("<a", "b"))
