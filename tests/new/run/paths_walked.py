import os
import sys
from pathlib import Path


def walked(top: Path) -> list[str]:
    rows: list[str] = []
    if sys.version_info >= (3, 12):
        for base, folders, files in top.walk():
            folders.sort()
            rows.append(f"{base.relative_to(top)} {folders} {sorted(files)}")
            if "skipped" in folders:
                folders.remove("skipped")
    else:
        for base, folders, files in os.walk(top):
            folders.sort()
            rows.append(f"{Path(base).relative_to(top)} {folders} {sorted(files)}")
            if "skipped" in folders:
                folders.remove("skipped")
    return rows


def main() -> None:
    top = Path("/tmp/typethon_paths_walked")
    for name in ["a/b/one.txt", "skipped/two.txt", "three.txt"]:
        (top / name).parent.mkdir(parents=True, exist_ok=True)
        (top / name).touch()
    print("\n".join(walked(top)))
    for base, folders, files in os.walk(top, topdown=False):
        for file in files:
            os.remove(Path(base, file))
        for folder in folders:
            os.rmdir(Path(base) / folder)
    top.rmdir()


if __name__ == "__main__":
    main()
