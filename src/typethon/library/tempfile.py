from __future__ import annotations


def candidate() -> str:
    for name in ["TMPDIR", "TEMP", "TMP"]:
        value = ttw__native_fs_env(name)
        if value != "" and ttw__native_fs_kind(value, True) == 2:
            return value
    for value in ["/tmp", "/var/tmp", "/usr/tmp"]:
        if ttw__native_fs_kind(value, True) == 2:
            return value
    return ttw__native_fs_getcwd()


def absolute(text: str) -> str:
    full = text if text.startswith("/") else ttw__native_fs_getcwd() + "/" + text
    parts: list[str] = []
    for part in full.split("/"):
        if part == "..":
            if len(parts) > 0:
                parts.pop()
        elif part != "" and part != ".":
            parts.append(part)
    return "/" + "/".join(parts)


def gettempdir() -> str:
    return absolute(candidate())


def gettempprefix() -> str:
    return "tmp"


def mkdtemp(suffix: str | None = None, prefix: str | None = None, dir: str | None = None) -> str:
    base = gettempdir() if dir is None else dir
    head = "tmp" if prefix is None else prefix
    tail = "" if suffix is None else suffix
    for _ in range(100):
        path = base.rstrip("/") + "/" + head + ttw__native_fs_random_name(8) + tail
        made = True
        try:
            ttw__native_fs_mkdir(path, 448)
        except FileExistsError:
            made = False
        if made:
            return absolute(path)
    raise FileExistsError("[Errno 17] No usable temporary directory name found")


class TemporaryDirectory:
    def __init__(
        self,
        suffix: str | None = None,
        prefix: str | None = None,
        dir: str | None = None,
        ignore_cleanup_errors: bool = False,
    ) -> None:
        self.name: str = mkdtemp(suffix, prefix, dir)
        self.ignore: bool = ignore_cleanup_errors

    def __enter__(self) -> str:
        return self.name

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        self.cleanup()

    def cleanup(self) -> None:
        if ttw__native_fs_kind(self.name, False) != 0:
            ttw__native_fs_rmtree(self.name, self.ignore)


__all__ = ["TemporaryDirectory", "gettempdir", "gettempprefix", "mkdtemp"]
