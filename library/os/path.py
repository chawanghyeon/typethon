from collections.abc import Sequence

from _environ import environ
from _system import FILE, FOLDER, LINK, checked, done, here, is_kind, stat_parts, target
from typethon import inout

__all__ = [
    "abspath",
    "altsep",
    "basename",
    "commonpath",
    "commonprefix",
    "curdir",
    "defpath",
    "devnull",
    "dirname",
    "exists",
    "expanduser",
    "expandvars",
    "extsep",
    "getatime",
    "getctime",
    "getmtime",
    "getsize",
    "isabs",
    "isdir",
    "isfile",
    "islink",
    "ismount",
    "join",
    "lexists",
    "normcase",
    "normpath",
    "pardir",
    "pathsep",
    "realpath",
    "relpath",
    "samefile",
    "sep",
    "split",
    "splitdrive",
    "splitext",
]
__lacks__ = {
    "samestat": "compare `st_ino` and `st_dev` of the two",
    "walk": "write `os.walk(top)`",
}

curdir = "."
pardir = ".."
extsep = "."
sep = "/"
pathsep = ":"
defpath = "/bin:/usr/bin"
altsep: None = None
devnull = "/dev/null"


def home_of(name: str) -> str: ...


def exists(path: AnyPath) -> bool:
    return is_kind(path, 0, True)


def lexists(path: AnyPath) -> bool:
    return is_kind(path, 0, False)


def isfile(path: AnyPath) -> bool:
    return is_kind(path, FILE, True)


def isdir(s: AnyPath) -> bool:
    return is_kind(s, FOLDER, True)


def islink(path: AnyPath) -> bool:
    return is_kind(path, LINK, False)


def ismount(path: AnyPath) -> bool:
    text = fspath(path)
    known = stat_parts(text, False)
    if len(known) == 1 or known[0] & 0o170000 == LINK:
        return False
    above = stat_parts(f"{text}/..", False)
    return len(above) > 1 and (known[2] != above[2] or known[1] == above[1])


def part_of(path: AnyPath, at: int) -> int:
    parts = stat_parts(checked(path, "stat"), True)
    done(parts[0], path)
    return parts[at]


def getsize(filename: AnyPath) -> int:
    return part_of(filename, 6)


def getatime(filename: AnyPath) -> float:
    return part_of(filename, 7) + 1e-9 * part_of(filename, 8)


def getmtime(filename: AnyPath) -> float:
    return part_of(filename, 9) + 1e-9 * part_of(filename, 10)


def getctime(filename: AnyPath) -> float:
    return part_of(filename, 11) + 1e-9 * part_of(filename, 12)


def samefile(f1: AnyPath, f2: AnyPath) -> bool:
    return part_of(f1, 1) == part_of(f2, 1) and part_of(f1, 2) == part_of(f2, 2)


def isabs(s: AnyPath) -> bool:
    text = fspath(s)
    return text.startswith("/")


def normcase(s: AnyPath) -> str:
    text = fspath(s)
    return text


def join(a: AnyPath, *p: AnyPath) -> str:
    path = fspath(a)
    for one in p:
        part = fspath(one)
        if part.startswith("/"):
            path = part
        elif not path or path.endswith("/"):
            path += part
        else:
            path = f"{path}/{part}"
    return path


def split(p: AnyPath) -> tuple[str, str]:
    text = fspath(p)
    at = text.rfind("/") + 1
    head = text[:at]
    bare = head.rstrip("/")
    return bare if bare else head, text[at:]


def basename(p: AnyPath) -> str:
    text = fspath(p)
    return text[text.rfind("/") + 1 :]


def dirname(p: AnyPath) -> str:
    return split(p)[0]


def splitdrive(p: AnyPath) -> tuple[str, str]:
    text = fspath(p)
    return "", text


def splitext(p: AnyPath) -> tuple[str, str]:
    text = fspath(p)
    start = text.rfind("/") + 1
    dot = text.rfind(".")
    if dot < start or not text[start:dot].strip("."):
        return text, ""
    return text[:dot], text[dot:]


def normpath(path: AnyPath) -> str:
    text = fspath(path)
    if not text:
        return "."
    lead = ""
    if text.startswith("/"):
        lead = "//" if text.startswith("//") and not text.startswith("///") else "/"
    kept: list[str] = []
    for part in text.split("/"):
        if part in ("", "."):
            continue
        if part != ".." or (not lead and not kept) or (kept and kept[-1] == ".."):
            kept.append(part)
        elif kept:
            kept.pop()
    whole = lead + "/".join(kept)
    return whole if whole else "."


def abspath(path: AnyPath) -> str:
    text = fspath(path)
    return normpath(text if text.startswith("/") else f"{here()}/{text}")


def relpath(path: AnyPath, start: AnyPath = curdir) -> str:
    if not fspath(path):
        raise ValueError("no path specified")
    base = [part for part in abspath(start).split("/") if part]
    parts = [part for part in abspath(path).split("/") if part]
    same = 0
    while same < min(len(base), len(parts)) and base[same] == parts[same]:
        same += 1
    out = [".."] * (len(base) - same) + parts[same:]
    return "/".join(out) if out else "."


def commonpath(paths: Sequence[str]) -> str:
    if not paths:
        raise ValueError("commonpath() arg is an empty sequence")
    rooted = paths[0].startswith("/")
    split: list[list[str]] = []
    for path in paths:
        if path.startswith("/") != rooted:
            raise ValueError("Can't mix absolute and relative paths")
        split.append([part for part in path.split("/") if part not in ("", ".")])
    low, high = min(split), max(split)
    same = 0
    while same < min(len(low), len(high)) and low[same] == high[same]:
        same += 1
    return ("/" if rooted else "") + "/".join(low[:same])


def commonprefix(m: Sequence[str]) -> str:
    if not m:
        return ""
    low, high = min(m), max(m)
    same = 0
    while same < min(len(low), len(high)) and low[same] == high[same]:
        same += 1
    return low[:same]


def expanduser(path: AnyPath) -> str:
    text = fspath(path)
    if not text.startswith("~"):
        return text
    stop = text.find("/")
    stop = len(text) if stop < 0 else stop
    home = environ.get("HOME", "") if stop == 1 and "HOME" in environ else home_of(text[1:stop])
    if not home:
        return text
    return (home.rstrip("/") + text[stop:]) or "/"


def variable_end(path: str, at: int) -> int:
    if path[at : at + 1] == "{":
        return path.find("}", at) + 1
    end = at
    while end < len(path) and path[end].isascii() and (path[end].isalnum() or path[end] == "_"):
        end += 1
    return end if end > at else 0


def expandvars(path: AnyPath) -> str:
    text = fspath(path)
    parts: list[str] = []
    at = 0
    while at < len(text):
        end = variable_end(text, at + 1) if text[at] == "$" else 0
        if end == 0:
            stop = text.find("$", at + 1)
            stop = len(text) if stop < 0 else stop
            parts.append(text[at:stop])
            at = stop
            continue
        name = text[at + 1 : end].strip("{}")
        parts.append(environ[name] if name in environ else text[at:end])
        at = end
    return "".join(parts)


def entered(base: str, name: str, links: inout[dict[str, str]], strict: bool) -> str:
    path = join(base, name)
    parts = stat_parts(path, False)
    if strict:
        done(parts[0], path)
    if len(parts) == 1 or parts[0] & 0o170000 != LINK:
        return path
    if path in links:
        if strict and links[path] == path:
            done(part_of(path, 0), path)
        return links[path]
    links[path] = path
    reached = walked(base, target(path), links, strict)
    links[path] = reached
    return reached


def walked(base: str, rest: str, links: inout[dict[str, str]], strict: bool) -> str:
    at = "/" if rest.startswith("/") else base
    for name in rest.split("/"):
        if name == "..":
            at = dirname(at)
        elif name not in ("", "."):
            at = entered(at, name, links, strict)
    return at


def realpath(filename: AnyPath, *, strict: bool = False) -> str:
    links: dict[str, str] = {}
    text = checked(filename, "lstat")
    return walked("/" if text.startswith("/") else here(), text, links, strict)
