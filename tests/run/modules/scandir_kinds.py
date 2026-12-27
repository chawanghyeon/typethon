import os
import tempfile


def kinds(entries: list[os.DirEntry[str]]) -> list[tuple[str, bool, bool, bool]]:
    return [(e.name, e.is_file(), e.is_dir(), e.is_symlink()) for e in entries]


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        for name in ("a", "b"):
            with open(os.path.join(folder, name), "w") as f:
                f.write(name)
        os.mkdir(os.path.join(folder, "c"))
        os.symlink("c", os.path.join(folder, "to_c"))
        os.symlink("nowhere", os.path.join(folder, "to_nothing"))
        entries = sorted(os.scandir(folder), key=lambda e: e.name)
        print(kinds(entries))
        print([(e.is_file(follow_symlinks=False), e.is_dir(follow_symlinks=False)) for e in entries])
        os.remove(os.path.join(folder, "b"))
        print(kinds(entries), sorted(os.listdir(folder)))
        try:
            for entry in os.scandir(os.path.join(folder, "b")):
                print(entry.name)
        except FileNotFoundError as e:
            print(e.strerror)


if __name__ == "__main__":
    main()
