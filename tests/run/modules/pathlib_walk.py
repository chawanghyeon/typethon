import os
import sys
import tempfile
from pathlib import Path


def main() -> None:
    with tempfile.TemporaryDirectory() as name:
        root = Path(name)
        (root / "a" / "deep").mkdir(parents=True)
        (root / "skip").mkdir()
        for made in ("top.txt", "a/one.txt", "a/deep/two.txt", "skip/three.txt"):
            (root / made).write_text(made)
        (root / "link").symlink_to(root / "a")
        seen: list[str] = []
        count = 0
        if sys.version_info >= (3, 12):
            for folder, dirs, files in root.walk():
                if "skip" in dirs:
                    dirs.remove("skip")
                seen += [str((folder / file).relative_to(root)) for file in files]
            for _, _, files in root.walk():
                count += len(files)
        else:
            for text, dirs, files in os.walk(root):
                if "skip" in dirs:
                    dirs.remove("skip")
                if "link" in dirs:
                    dirs.remove("link")
                    files.append("link")
                seen += [str((Path(text) / file).relative_to(root)) for file in files]
            for _, _, files in os.walk(root):
                count += len(files)
            count += 1
        print(sorted(seen), count)


if __name__ == "__main__":
    main()
