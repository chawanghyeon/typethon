import os
import shlex
import subprocess
import sys

__all__ = ["Error", "open", "open_new", "open_new_tab"]
__lacks__ = {
    "get": "call `webbrowser.open(url)`, which asks the commands in the variable `BROWSER` first",
    "register": "name the command in the environment variable `BROWSER`",
}


class Error(Exception):
    pass


def shown_by(line: str, url: str) -> bool:
    stays = line.endswith("&")
    words = [word.replace("%s", url) for word in shlex.split(line.removesuffix("&"))]
    if "%s" not in line:
        words.append(url)
    try:
        child = subprocess.Popen(words, start_new_session=stays)
    except OSError:
        return False
    return child.poll() is None or child.returncode == 0 if stays else child.wait() == 0


def open(url: str, new: int = 0, autoraise: bool = True) -> bool:
    asked = [line for line in os.environ.get("BROWSER", "").split(os.pathsep) if line]
    asked.append("open" if sys.platform == "darwin" else "xdg-open")
    return any(shown_by(line, url) for line in asked)


def open_new(url: str) -> bool:
    return open(url, 1)


def open_new_tab(url: str) -> bool:
    return open(url, 2)
