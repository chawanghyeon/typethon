from __future__ import annotations


def entries_of(folder: str) -> list[str]:
    count = ttw__native_fs_scan(folder)
    try:
        return [ttw__native_fs_scan_name(i) for i in range(count)]
    finally:
        ttw__native_fs_scan_free()
