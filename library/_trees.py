from typethon import Raw

from _system import checked

__all__ = ["remove_tree"]

IS_LINK = 4294967296


def tree_remove(path: str, ignores: bool, forces: bool, wrong: Raw[int]) -> str: ...


def remove_tree(path: AnyPath, ignores: bool, forces: bool) -> None:
    text = fspath(path)
    if ignores and "\0" in text:
        return
    wrong: Raw[int] = raw_new(1)
    place = tree_remove(checked(text, "lstat"), ignores, forces, wrong)
    code = raw_at(wrong, 0)
    raw_free(wrong)
    if code == IS_LINK:
        raise OSError("Cannot call rmtree on a symbolic link")
    if code != 0:
        raise os_error(code, os_error_text(code), place)
