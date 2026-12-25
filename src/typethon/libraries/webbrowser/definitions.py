from __future__ import annotations

import sys

from typethon.libraries.shlex.definitions import split
from typethon.libraries.subprocess.definitions import launched


class Error(Exception):
    pass


def starters() -> list[str]:
    named = ttw__native_fs_env("BROWSER")
    asked = [part for part in named.split(":") if part != ""]
    return [*asked, "open" if sys.platform == "darwin" else "xdg-open"]


def shown_by(line: str, url: str) -> bool:
    waits = not line.endswith("&")
    words = split(line.removesuffix("&"))
    argv = [word.replace("%s", url) for word in words] if "%s" in line else [*words, url]
    try:
        child = launched(argv, None, None, None, False, None, None, not waits)
    except OSError:
        return False
    return not waits or ttw__native_fs_proc_reap(child.pid, -1.0) == 0


def open(url: str, new: int = 0, autoraise: bool = True) -> bool:
    return any(shown_by(line, url) for line in starters())


def open_new(url: str) -> bool:
    return open(url, 1)


def open_new_tab(url: str) -> bool:
    return open(url, 2)


__all__ = ["Error", "open", "open_new", "open_new_tab"]
