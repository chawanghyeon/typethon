from __future__ import annotations

from typethon import inout


class Options:
    def __init__(self, root: str, recursive: bool, hidden: bool) -> None:
        self.root: str = root
        self.recursive: bool = recursive
        self.hidden: bool = hidden


def has_magic(s: str) -> bool:
    return "*" in s or "?" in s or "[" in s


def is_hidden(name: str) -> bool:
    return name.startswith(".")


def path_join(a: str, b: str) -> str:
    if b.startswith("/") or a == "":
        return b
    if a.endswith("/"):
        return a + b
    return a + "/" + b


def join(a: str, b: str) -> str:
    if a == "" or b == "":
        return a if a != "" else b
    return path_join(a, b)


def dirname_of(p: str) -> str:
    head = p[: p.rfind("/") + 1]
    if head != "" and head != "/" * len(head):
        return head.rstrip("/")
    return head


def basename_of(p: str) -> str:
    return p[p.rfind("/") + 1 :]


def lexists(path: str) -> bool:
    try:
        return ttw__native_fs_kind(path, False) != 0
    except OSError:
        return False


def isdir(path: str) -> bool:
    try:
        return ttw__native_fs_kind(path, True) == 2
    except OSError:
        return False


def scanned(directory: str) -> list[str]:
    out: list[str] = []
    try:
        count = ttw__native_fs_scan(directory if directory != "" else ".")
    except OSError:
        return out
    for i in range(count):
        out.append(ttw__native_fs_scan_name(i))
    ttw__native_fs_scan_free()
    return out


def listing(directory: str, dironly: bool) -> list[str]:
    names = scanned(directory)
    if not dironly:
        return names
    return [name for name in names if isdir(join(directory, name))]


def class_end(pat: str, i: int) -> int:
    j = i
    if j < len(pat) and pat[j] == "!":
        j += 1
    if j < len(pat) and pat[j] == "]":
        j += 1
    while j < len(pat) and pat[j] != "]":
        j += 1
    return j


def class_has(ch: str, items: str) -> bool:
    k = 0
    while k < len(items):
        if k + 2 < len(items) and items[k + 1] == "-":
            if items[k] <= ch and ch <= items[k + 2]:
                return True
            k += 3
        else:
            if items[k] == ch:
                return True
            k += 1
    return False


def tokens_of(pat: str) -> list[str]:
    out: list[str] = []
    i = 0
    while i < len(pat):
        c = pat[i]
        i += 1
        if c == "*":
            if len(out) == 0 or out[-1] != "*":
                out.append("*")
        elif c == "?":
            out.append("?")
        elif c == "[":
            j = class_end(pat, i)
            if j >= len(pat):
                out.append("L[")
            else:
                out.append("S" + pat[i:j])
                i = j + 1
        else:
            out.append("L" + c)
    return out


def single(token: str, ch: str) -> bool:
    if token == "?":
        return True
    if token.startswith("L"):
        return token[1:] == ch
    stuff = token[1:]
    if stuff.startswith("!"):
        return not class_has(ch, stuff[1:])
    return class_has(ch, stuff)


def run(tokens: list[str], name: str) -> bool:
    t = 0
    n = 0
    star = -1
    mark = 0
    while n < len(name):
        if t < len(tokens) and tokens[t] == "*":
            star = t
            mark = n
            t += 1
        elif t < len(tokens) and single(tokens[t], name[n]):
            t += 1
            n += 1
        elif star >= 0:
            mark += 1
            n = mark
            t = star + 1
        else:
            return False
    while t < len(tokens) and tokens[t] == "*":
        t += 1
    return t == len(tokens)


def matching(o: Options, directory: str, pattern: str, dironly: bool) -> list[str]:
    names = listing(directory, dironly)
    if not (o.hidden or is_hidden(pattern)):
        names = [name for name in names if not is_hidden(name)]
    tokens = tokens_of(pattern)
    return [name for name in names if run(tokens, name)]


def fixed(directory: str, basename: str) -> list[str]:
    if basename != "":
        return [basename] if lexists(join(directory, basename)) else []
    return [basename] if isdir(directory) else []


def below(o: Options, directory: str, dironly: bool, out: inout[list[str]]) -> None:
    for x in listing(directory, dironly):
        if o.hidden or not is_hidden(x):
            out.append(x)
            sub: list[str] = []
            below(o, join(directory, x) if directory != "" else x, dironly, sub)
            for y in sub:
                out.append(join(x, y))


def everything(o: Options, directory: str, dironly: bool) -> list[str]:
    out: list[str] = [""]
    below(o, directory, dironly, out)
    return out


def names_in(o: Options, directory: str, basename: str, dironly: bool) -> list[str]:
    if not has_magic(basename):
        return fixed(directory, basename)
    if o.recursive and basename == "**":
        return everything(o, directory, dironly)
    return matching(o, directory, basename, dironly)


def walk(o: Options, pathname: str, dironly: bool, out: inout[list[str]]) -> None:
    dirname = dirname_of(pathname)
    basename = basename_of(pathname)
    if not has_magic(pathname):
        found = fixed(join(o.root, dirname), "") if basename == "" else fixed(o.root, pathname)
        if len(found) > 0:
            out.append(pathname)
        return
    if dirname == "":
        out.extend(names_in(o, o.root, basename, dironly))
        return
    dirs: list[str] = []
    if dirname != pathname and has_magic(dirname):
        walk(o, dirname, True, dirs)
    else:
        dirs.append(dirname)
    for d in dirs:
        for name in names_in(o, join(o.root, d), basename, dironly):
            out.append(path_join(d, name))


def glob(
    pathname: str, root_dir: str | None = None, recursive: bool = False, include_hidden: bool = False
) -> list[str]:
    root = ""
    if root_dir is not None:
        root = root_dir
    out: list[str] = []
    walk(Options(root, recursive, include_hidden), pathname, False, out)
    if (pathname == "" or (recursive and pathname[:2] == "**")) and len(out) > 0 and out[0] == "":
        return out[1:]
    return out


def iglob(
    pathname: str, root_dir: str | None = None, recursive: bool = False, include_hidden: bool = False
) -> list[str]:
    return glob(pathname, root_dir, recursive, include_hidden)


def escape(pathname: str) -> str:
    out: list[str] = []
    for c in pathname:
        out.append("[" + c + "]" if c == "*" or c == "?" or c == "[" else c)
    return "".join(out)


__all__ = ["escape", "glob", "has_magic", "iglob"]
