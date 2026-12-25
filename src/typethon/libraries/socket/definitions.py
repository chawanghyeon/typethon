from __future__ import annotations


def gethostname() -> str:
    return ttw__native_fs_uname(1)


__all__ = ["gethostname"]
