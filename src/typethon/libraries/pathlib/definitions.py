from __future__ import annotations

from typing import NewType

from typethon import inout

Path = NewType("Path", str)


def normal(text: str) -> str:
    rooted = text.startswith("/")
    double = text.startswith("//") and not text.startswith("///")
    parts: list[str] = []
    for part in text.split("/"):
        if part != "" and part != ".":
            parts.append(part)
    body = "/".join(parts)
    if not rooted:
        return body if body != "" else "."
    return "//" + body if double else "/" + body


def join_text(acc: str, part: str) -> str:
    if part.startswith("/") or acc == "":
        return part
    if acc.endswith("/"):
        return acc + part
    return acc + "/" + part


def join_all(first: str, parts: tuple[str, ...]) -> str:
    acc = first
    for part in parts:
        acc = join_text(acc, part)
    return acc


def child(base: str, name: str) -> str:
    return name if base == "." else join_text(base, name)


def root_of(text: str) -> str:
    if not text.startswith("/"):
        return ""
    if text.startswith("//") and not text.startswith("///"):
        return "//"
    return "/"


def parent_text(text: str) -> str:
    i = text.rfind("/")
    if i < 0:
        return "."
    if text[:i].strip("/") == "":
        return text[: i + 1]
    return text[:i]


def name_of(text: str) -> str:
    return "" if text == "." else text.rpartition("/")[2]


def suffix_of(name: str) -> str:
    i = name.rfind(".")
    if 0 < i and i < len(name) - 1:
        return name[i:]
    return ""


def pieces(text: str) -> list[str]:
    out: list[str] = []
    if text == ".":
        return out
    root = root_of(text)
    if root != "":
        out.append(root)
    for part in text.split("/"):
        if part != "":
            out.append(part)
    return out


def Path__make(*parts: str) -> Path:
    return ttw__native_fs_raw(normal(join_all("", parts)))


def Path__divide(p: Path, other: str) -> Path:
    return ttw__native_fs_raw(normal(join_text(str(p), other)))


def Path__joinpath(p: Path, *others: str) -> Path:
    return ttw__native_fs_raw(normal(join_all(str(p), others)))


def Path__name(p: Path) -> str:
    return name_of(str(p))


def Path__suffix(p: Path) -> str:
    return suffix_of(name_of(str(p)))


def Path__suffixes(p: Path) -> list[str]:
    name = name_of(str(p))
    out: list[str] = []
    if name.endswith("."):
        return out
    bits = name.lstrip(".").split(".")
    for i in range(1, len(bits)):
        out.append("." + bits[i])
    return out


def Path__stem(p: Path) -> str:
    name = name_of(str(p))
    i = name.rfind(".")
    if 0 < i and i < len(name) - 1:
        return name[:i]
    return name


def Path__parent(p: Path) -> Path:
    return ttw__native_fs_raw(parent_text(str(p)))


def Path__parents(p: Path) -> list[Path]:
    text = str(p)
    out: list[Path] = []
    up = parent_text(text)
    while up != text:
        out.append(ttw__native_fs_raw(up))
        text = up
        up = parent_text(text)
    return out


def Path__parts(p: Path) -> tuple[str, ...]:
    return tuple(pieces(str(p)))


def Path__anchor(p: Path) -> str:
    return root_of(str(p))


def Path__drive(p: Path) -> str:
    return ""


def Path__root(p: Path) -> str:
    return root_of(str(p))


def Path__as_posix(p: Path) -> str:
    return str(p)


def Path__is_absolute(p: Path) -> bool:
    return str(p).startswith("/")


def Path__exists(p: Path) -> bool:
    return ttw__native_fs_kind(str(p), True) != 0


def Path__is_file(p: Path) -> bool:
    return ttw__native_fs_kind(str(p), True) == 1


def Path__is_dir(p: Path) -> bool:
    return ttw__native_fs_kind(str(p), True) == 2


def Path__is_symlink(p: Path) -> bool:
    return ttw__native_fs_kind(str(p), False) == 3


def Path__samefile(p: Path, other: str) -> bool:
    return ttw__native_fs_samefile(str(p), other)


def Path__stat(p: Path, *, follow_symlinks: bool = True) -> _os_stat_result:
    return _os_stat_result(str(p), follow_symlinks)


def Path__lstat(p: Path) -> _os_stat_result:
    return _os_stat_result(str(p), False)


def line_ending(newline: str | None) -> str:
    if newline is None or newline == "":
        return "\n"
    if newline != "\n" and newline != "\r" and newline != "\r\n":
        raise ValueError(f"illegal newline value: {newline!r}")
    return newline


def decoded(raw: bytes, errors: str | None) -> str:
    if errors is None or errors == "strict":
        return raw.decode()
    if errors == "ignore":
        return raw.decode(errors="ignore")
    if errors == "replace":
        return raw.decode(errors="replace")
    raise LookupError(f"unknown error handler name '{errors}'")


def plain_newlines(text: str, newline: str | None) -> str:
    line_ending(newline)
    if newline is None and "\r" in text:
        return text.replace("\r\n", "\n").replace("\r", "\n")
    return text


def Path__read_text(p: Path, encoding: str | None = None, errors: str | None = None, newline: str | None = None) -> str:
    return plain_newlines(decoded(ttw__native_fs_read_bytes(str(p)), errors), newline)


def Path__read_text_coded(p: Path, encoding: str | None, errors: str | None = None, newline: str | None = None) -> str:
    raw = ttw__native_fs_read_bytes(str(p))
    name = encoding if encoding is not None else "utf-8"
    if errors == "ignore":
        return plain_newlines(raw.decode(name, errors="ignore"), newline)
    if errors == "replace":
        return plain_newlines(raw.decode(name, errors="replace"), newline)
    return plain_newlines(raw.decode(name), newline)


def ended(data: str, newline: str | None) -> str:
    end = line_ending(newline)
    return data if end == "\n" else data.replace("\n", end)


def Path__write_text(
    p: Path, data: str, encoding: str | None = None, errors: str | None = None, newline: str | None = None
) -> int:
    with open(p, "w") as f:
        f.write(ended(data, newline))
    return len(data)


def Path__write_text_coded(
    p: Path, data: str, encoding: str | None, errors: str | None = None, newline: str | None = None
) -> int:
    name, text = encoding if encoding is not None else "utf-8", ended(data, newline)
    if errors == "ignore":
        ttw__native_fs_write_bytes(str(p), text.encode(name, errors="ignore"))
    elif errors == "replace":
        ttw__native_fs_write_bytes(str(p), text.encode(name, errors="replace"))
    else:
        ttw__native_fs_write_bytes(str(p), text.encode(name))
    return len(data)


def Path__read_bytes(p: Path) -> bytes:
    return ttw__native_fs_read_bytes(str(p))


def Path__write_bytes(p: Path, data: bytes) -> int:
    return ttw__native_fs_write_bytes(str(p), data)


def Path__mkdir(p: Path, mode: int = 511, parents: bool = False, exist_ok: bool = False) -> None:
    text = str(p)
    try:
        ttw__native_fs_mkdir(text, mode)
    except FileNotFoundError:
        if not parents or parent_text(text) == text:
            raise
        Path__mkdir(Path__parent(p), 511, True, True)
        Path__mkdir(p, mode, False, exist_ok)
    except OSError:
        if not exist_ok or not Path__is_dir(p):
            raise


def Path__rmdir(p: Path) -> None:
    ttw__native_fs_rmdir(str(p))


def Path__unlink(p: Path, missing_ok: bool = False) -> None:
    try:
        ttw__native_fs_unlink(str(p))
    except FileNotFoundError:
        if not missing_ok:
            raise


def Path__touch(p: Path, mode: int = 438, exist_ok: bool = True) -> None:
    ttw__native_fs_touch(str(p), exist_ok, mode)


def Path__chmod(p: Path, mode: int) -> None:
    ttw__native_fs_chmod(str(p), mode)


def Path__symlink_to(p: Path, target: str) -> None:
    ttw__native_fs_symlink(target, str(p))


def Path__readlink(p: Path) -> Path:
    return ttw__native_fs_raw(ttw__native_fs_readlink(str(p)))


def Path__rename(p: Path, target: str) -> Path:
    ttw__native_fs_rename(str(p), target)
    return Path__make(target)


def Path__replace(p: Path, target: str) -> Path:
    return Path__rename(p, target)


def listing(base: str) -> list[str]:
    out: list[str] = []
    count = ttw__native_fs_scan(base)
    for i in range(count):
        out.append(ttw__native_fs_scan_name(i))
    ttw__native_fs_scan_free()
    return out


def quiet_listing(base: str) -> list[str]:
    try:
        return listing(base)
    except PermissionError:
        return []


def Path__iterdir(p: Path) -> list[Path]:
    text = str(p)
    out: list[Path] = []
    for name in listing(text):
        out.append(ttw__native_fs_raw(normal(join_text(text, name))))
    return out


def one(c: str, pat: str, j: int) -> int:
    ch = pat[j]
    if ch == "?":
        return j + 1
    if ch == "[":
        end = class_end(pat, j)
        if end < 0:
            return j + 1 if c == "[" else -1
        return end + 1 if in_class(c, pat, j + 1, end) else -1
    return j + 1 if c == ch else -1


def class_end(pat: str, j: int) -> int:
    k = j + 1
    if k < len(pat) and pat[k] == "!":
        k += 1
    if k < len(pat) and pat[k] == "]":
        k += 1
    while k < len(pat) and pat[k] != "]":
        k += 1
    return k if k < len(pat) else -1


def in_class(c: str, pat: str, start: int, end: int) -> bool:
    k = start
    negate = pat[k] == "!"
    if negate:
        k += 1
    found = False
    while k < end:
        if k + 2 < end and pat[k + 1] == "-":
            if pat[k] <= c and c <= pat[k + 2]:
                found = True
            k += 3
        else:
            if pat[k] == c:
                found = True
            k += 1
    return found != negate


def wild(name: str, pat: str) -> bool:
    i = 0
    j = 0
    star = -1
    mark = 0
    while i < len(name):
        if j < len(pat) and pat[j] == "*":
            star = j
            mark = i
            j += 1
            continue
        step = one(name[i], pat, j) if j < len(pat) else -1
        if step >= 0:
            i += 1
            j = step
        elif star >= 0:
            mark += 1
            i = mark
            j = star + 1
        else:
            return False
    while j < len(pat) and pat[j] == "*":
        j += 1
    return j == len(pat)


def has_wild(seg: str) -> bool:
    return "*" in seg or "?" in seg or "[" in seg


def glob_segments(pattern: str) -> list[str]:
    if pattern.startswith("/"):
        raise NotImplementedError("Non-relative patterns are unsupported")
    segs: list[str] = []
    for part in pattern.split("/"):
        if part != "" and part != ".":
            segs.append(part)
    if len(segs) == 0:
        raise ValueError(f"Unacceptable pattern: {pattern!r}")
    return segs


def glob_star(base: str, segs: list[str], idx: int, seen: inout[set[tuple[str, int]]], out: inout[list[str]]) -> None:
    if (base, idx) in seen:
        return
    seen.add((base, idx))
    glob_walk(base, segs, idx + 1, seen, out)
    for name in quiet_listing(base):
        sub = child(base, name)
        if ttw__native_fs_kind(sub, False) == 2:
            glob_walk(sub, segs, idx, seen, out)


def glob_wild(base: str, segs: list[str], idx: int, seen: inout[set[tuple[str, int]]], out: inout[list[str]]) -> None:
    last = idx + 1 == len(segs)
    for name in quiet_listing(base):
        if not wild(name, segs[idx]):
            continue
        sub = child(base, name)
        if last:
            out.append(sub)
        elif ttw__native_fs_kind(sub, True) == 2:
            glob_walk(sub, segs, idx + 1, seen, out)


def glob_fixed(base: str, segs: list[str], idx: int, seen: inout[set[tuple[str, int]]], out: inout[list[str]]) -> None:
    sub = child(base, segs[idx])
    found = ttw__native_fs_kind(sub, True)
    if idx + 1 == len(segs) and found != 0:
        out.append(sub)
    elif idx + 1 < len(segs) and found == 2:
        glob_walk(sub, segs, idx + 1, seen, out)


def glob_walk(base: str, segs: list[str], idx: int, seen: inout[set[tuple[str, int]]], out: inout[list[str]]) -> None:
    if idx == len(segs):
        out.append(base)
    elif segs[idx] == "**":
        glob_star(base, segs, idx, seen, out)
    elif has_wild(segs[idx]):
        glob_wild(base, segs, idx, seen, out)
    else:
        glob_fixed(base, segs, idx, seen, out)


def Path__glob(p: Path, pattern: str) -> list[Path]:
    segs = glob_segments(pattern)
    base = str(p)
    found: list[str] = []
    seen: set[tuple[str, int]] = set()
    if ttw__native_fs_kind(base, True) == 2:
        glob_walk(base, segs, 0, seen, found)
    out: list[Path] = []
    dirs_only = pattern.endswith("/")
    for text in found:
        if not dirs_only or ttw__native_fs_kind(text, True) == 2:
            out.append(ttw__native_fs_raw(text))
    return out


def Path__rglob(p: Path, pattern: str) -> list[Path]:
    return Path__glob(p, "**/" + pattern)


def Path__absolute(p: Path) -> Path:
    text = str(p)
    if text.startswith("/"):
        return p
    return ttw__native_fs_raw(normal(join_text(ttw__native_fs_getcwd(), text)))


class Links:
    def __init__(self) -> None:
        self.found: dict[str, str] = {}
        self.looped: bool = False


def is_link(path: str, strict: bool) -> bool:
    kind = 0
    try:
        kind = ttw__native_fs_kind(path, False)
    except OSError:
        if strict:
            raise
        return False
    if strict and kind == 0:
        ttw__native_fs_size(path)
    return kind == 3


def entered(base: str, name: str, strict: bool, links: inout[Links]) -> str:
    here = join_text(base, name)
    if not is_link(here, strict):
        return here
    if here in links.found:
        known = links.found[here]
        links.looped = known == ""
        return here if known == "" else known
    links.found[here] = ""
    reached = walked(base, ttw__native_fs_readlink(here), strict, links)
    if not links.looped:
        links.found[here] = reached
    return reached


def walked(base: str, rest: str, strict: bool, links: inout[Links]) -> str:
    at = "/" if rest.startswith("/") else base
    for part in rest.split("/"):
        if part == "" or part == ".":
            continue
        if links.looped:
            at = join_text(at, part)
        elif part == "..":
            at = parent_text(at)
        else:
            at = entered(at, part, strict, links)
    return at


def without_parents(text: str) -> str:
    at = "/"
    for part in text.split("/"):
        if part == "..":
            at = parent_text(at)
        elif part != "":
            at = join_text(at, part)
    return at


def loops(path: str) -> bool:
    try:
        ttw__native_fs_size(path)
    except (FileNotFoundError, NotADirectoryError, PermissionError):
        return False
    except OSError:
        return True
    return False


def Path__resolve(p: Path, strict: bool = False) -> Path:
    text = str(p)
    if "\x00" in text:
        raise ValueError("lstat: embedded null character in path")
    links = Links()
    found = walked("/" if text.startswith("/") else ttw__native_fs_getcwd(), text, strict, links)
    if links.looped:
        found = without_parents(found)
        if strict or loops(found):
            raise RuntimeError(f"Symlink loop from {found!r}")
    return ttw__native_fs_raw(found)


def Path__expanduser(p: Path) -> Path:
    text = str(p)
    if not text.startswith("~"):
        return p
    home = ttw__native_fs_expanduser(text)
    if home.startswith("~"):
        raise RuntimeError("Could not determine home directory.")
    return ttw__native_fs_raw(normal(home))


def Path__cwd() -> Path:
    return ttw__native_fs_raw(ttw__native_fs_getcwd())


def Path__home() -> Path:
    return Path__expanduser(ttw__native_fs_raw("~"))


def Path__with_name(p: Path, name: str) -> Path:
    text = str(p)
    if name_of(text) == "":
        raise ValueError(f"PosixPath({text!r}) has an empty name")
    if name == "" or "/" in name or name == ".":
        raise ValueError(f"Invalid name {name!r}")
    return ttw__native_fs_raw(normal(join_text(parent_text(text), name)))


def Path__with_stem(p: Path, stem: str) -> Path:
    return Path__with_name(p, stem + suffix_of(name_of(str(p))))


def Path__with_suffix(p: Path, suffix: str) -> Path:
    text = str(p)
    if "/" in suffix or (suffix != "" and not suffix.startswith(".")) or suffix == ".":
        raise ValueError(f"Invalid suffix {suffix!r}")
    name = name_of(text)
    if name == "":
        raise ValueError(f"PosixPath({text!r}) has an empty name")
    stem = name[: len(name) - len(suffix_of(name))]
    return ttw__native_fs_raw(normal(join_text(parent_text(text), stem + suffix)))


def relative_text(text: str, other: str) -> str | None:
    a = pieces(text)
    b = pieces(other)
    if text.startswith("/") != other.startswith("/") or len(b) > len(a):
        return None
    for i in range(len(b)):
        if a[i] != b[i]:
            return None
    out = ""
    for i in range(len(b), len(a)):
        out = join_text(out, a[i])
    return normal(out)


def Path__relative_to(p: Path, other: str) -> Path:
    found = relative_text(str(p), normal(other))
    if found is None:
        raise ValueError(f"{str(p)!r} is not in the subpath of {normal(other)!r}")
    return ttw__native_fs_raw(found)


def Path__is_relative_to(p: Path, other: str) -> bool:
    return relative_text(str(p), normal(other)) is not None


def Path__match(p: Path, pattern: str) -> bool:
    pats = pieces(normal(pattern))
    parts = pieces(str(p))
    if len(pats) == 0:
        raise ValueError("empty pattern")
    if len(pats) > len(parts) or (pattern.startswith("/") and len(pats) != len(parts)):
        return False
    for i in range(len(pats)):
        if not wild(parts[len(parts) - 1 - i], pats[len(pats) - 1 - i]):
            return False
    return True


__all__ = ["Path", "Path__cwd", "Path__home"]
