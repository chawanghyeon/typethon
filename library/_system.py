from typethon import Raw

__all__ = [
    "FILE",
    "FOLDER",
    "LINK",
    "checked",
    "done",
    "done_to",
    "fdopen",
    "here",
    "is_kind",
    "list_folder",
    "owner_name",
    "owner_number",
    "small",
    "stat_of",
    "stat_parts",
    "target",
]

FOLDER = 0o040000
FILE = 0o100000
LINK = 0o120000

fdopen = open


def path_stat(path: str, follow: bool, into: Raw[int]) -> int: ...


def file_stat(file: int, into: Raw[int]) -> int: ...


def path_target(path: str, wrong: Raw[int]) -> str: ...


def folder_list(path: str, wrong: Raw[int]) -> str: ...


def folder_here(wrong: Raw[int]) -> str: ...


def owner_name(number: int, is_group: bool) -> str: ...


def owner_number(name: str, is_group: bool) -> int: ...


def checked(path: AnyPath, name: str) -> str:
    text = fspath(path)
    if "\0" in text:
        raise ValueError(f"{name}: embedded null character in path")
    return text


def done(found: int, path: AnyPath | None = None) -> int:
    if found < 0:
        raise os_error(-found, os_error_text(-found), None if path is None else fspath(path))
    return found


def done_to(found: int, path: AnyPath, other: AnyPath) -> None:
    if found < 0:
        raise os_error_of_two(-found, fspath(path), fspath(other))


def small(number: int) -> int:
    if number > 2147483647:
        raise OverflowError("signed integer is greater than maximum")
    if number < -2147483648:
        raise OverflowError("signed integer is less than minimum")
    return number


def stat_parts(path: str, follow: bool) -> list[int]:
    return stat_told(path, -1, follow) if path else [-2]


def stat_of(file: int) -> list[int]:
    return stat_told("", file, True)


def stat_told(path: str, file: int, follow: bool) -> list[int]:
    into: Raw[int] = raw_new(18)
    for at in range(18):
        raw_put(into, at, 0)
    found = path_stat(path, follow, into) if path else file_stat(file, into)
    parts = [raw_at(into, at) for at in range(18)]
    raw_free(into)
    return parts if found >= 0 else [found]


def is_kind(path: AnyPath, kind: int, follow: bool) -> bool:
    text = fspath(path)
    if "\0" in text:
        return False
    parts = stat_parts(text, follow)
    return len(parts) > 1 and (kind == 0 or parts[0] & 0o170000 == kind)


def target(path: AnyPath) -> str:
    wrong: Raw[int] = raw_new(1)
    found = path_target(checked(path, "readlink"), wrong)
    code = raw_at(wrong, 0)
    raw_free(wrong)
    done(-code, path)
    return found


def here() -> str:
    wrong: Raw[int] = raw_new(1)
    found = folder_here(wrong)
    code = raw_at(wrong, 0)
    raw_free(wrong)
    done(-code)
    return found


def list_folder(path: AnyPath, name: str) -> list[str]:
    wrong: Raw[int] = raw_new(1)
    found = folder_list(checked(path, name), wrong)
    code = raw_at(wrong, 0)
    raw_free(wrong)
    done(-code, path)
    parts = found.split("\0")
    parts.pop()
    return parts
