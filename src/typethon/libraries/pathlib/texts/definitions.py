from __future__ import annotations

from typethon.libraries.pathlib.patterns.definitions import wild

PYTHON: int = 0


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


def suffix_of(name: str) -> str:
    if PYTHON >= 314:
        bare = name.lstrip(".")
        at = bare.rfind(".")
        return bare[at:] if at >= 0 else ""
    i = name.rfind(".")
    return name[i:] if 0 < i and i < len(name) - 1 else ""


def stem_of(name: str) -> str:
    return name[: len(name) - len(suffix_of(name))]


def suffixes_of(name: str) -> list[str]:
    if PYTHON < 314 and name.endswith("."):
        return []
    return ["." + bit for bit in name.lstrip(".").split(".")[1:]]


def parent_texts(text: str) -> list[str]:
    out: list[str] = []
    at = text
    up = parent_text(at)
    while up != at:
        out.append(up)
        at = up
        up = parent_text(at)
    return out


def check_new_name(name: str) -> None:
    if name == "" or "/" in name or name == ".":
        raise ValueError(f"Invalid name {name!r}")


def with_name_text(text: str, name: str, kind: str) -> str:
    if PYTHON >= 313:
        check_new_name(name)
    if name_of(text) == "":
        raise ValueError(f"{kind}({text!r}) has an empty name")
    check_new_name(name)
    return normal(join_text(parent_text(text), name))


def with_stem_text(text: str, stem: str, kind: str) -> str:
    suffix = suffix_of(name_of(text))
    if PYTHON >= 313 and suffix != "" and stem == "":
        raise ValueError(f"{kind}({text!r}) has a non-empty suffix")
    return with_name_text(text, stem + suffix, kind)


def check_suffix(suffix: str) -> None:
    alone = suffix == "." and PYTHON < 314
    inside = "/" in suffix and PYTHON < 313
    if (suffix != "" and not suffix.startswith(".")) or alone or inside:
        raise ValueError(f"Invalid suffix {suffix!r}")


def with_suffix_text(text: str, suffix: str, kind: str) -> str:
    if PYTHON < 313:
        check_suffix(suffix)
    name = name_of(text)
    if name == "":
        raise ValueError(f"{kind}({text!r}) has an empty name")
    check_suffix(suffix)
    return with_name_text(text, stem_of(name) + suffix, kind)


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


def outside(text: str, base: str) -> str:
    if PYTHON >= 312:
        return f"{text!r} is not in the subpath of {base!r}"
    shown = "" if base == "." else base
    return f"{text!r} is not in the subpath of {shown!r} OR one path is relative and the other is absolute."


def base_text(method: str, other: str, others: tuple[str, ...]) -> str:
    if PYTHON >= 314 and len(others) > 0:
        raise TypeError(f"PurePath.{method}() takes 2 positional arguments but {len(others) + 2} were given")
    return normal(join_all(other, others))


def relative_from(text: str, base: str, walk_up: bool) -> str:
    at = base
    steps = ""
    while True:
        found = relative_text(text, at)
        if found is not None:
            return normal(steps + found)
        if not walk_up:
            raise ValueError(outside(text, base))
        if name_of(at) == "..":
            raise ValueError(f"'..' segment in {base!r} cannot be walked")
        up = parent_text(at)
        if up == at:
            raise ValueError(f"{text!r} and {base!r} have different anchors")
        at = up
        steps += "../"


def matches(text: str, pattern: str) -> bool:
    pats = pieces(normal(pattern))
    parts = pieces(text)
    if len(pats) == 0:
        raise ValueError("empty pattern")
    if len(pats) > len(parts) or (pattern.startswith("/") and len(pats) != len(parts)):
        return False
    for i in range(len(pats)):
        if not wild(parts[len(parts) - 1 - i], pats[len(pats) - 1 - i]):
            return False
    return True


def segments(text: str) -> list[str]:
    return [""] if text == "." else text.split("/")


def fits_from(parts: list[str], j: int, pats: list[str], i: int) -> bool:
    if i == len(pats):
        return j == len(parts)
    pat = pats[i]
    if pat != "**":
        if j == len(parts) or (pat == "*" and parts[j] == "") or not wild(parts[j], pat):
            return False
        return fits_from(parts, j + 1, pats, i + 1)
    if i + 1 == len(pats):
        return j < len(parts)
    for k in range(j, len(parts)):
        if (k - j != 1 or parts[j] != "") and fits_from(parts, k, pats, i + 1):
            return True
    return False


def matches_whole(text: str, pattern: str) -> bool:
    return fits_from(segments(text), 0, segments(normal(pattern)), 0)


def uri_of(text: str, refusal: str) -> str:
    if not text.startswith("/"):
        raise ValueError(refusal)
    out: list[str] = []
    for b in text.encode():
        c = chr(b)
        out.append(c if b < 128 and (c.isalnum() or c in "_.-~/") else f"%{b:02X}")
    return "file://" + "".join(out)
