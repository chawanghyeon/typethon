import os
import shutil
import tarfile
import tempfile


def under(top: str) -> list[str]:
    return sorted(os.path.relpath(os.path.join(at, name), top) for at, folders, names in os.walk(top) for name in folders + names)


def main() -> None:
    with tempfile.TemporaryDirectory() as given:
        top = os.path.realpath(given)
        os.makedirs(top + "/tree/sub")
        for name in ("a.txt", "sub/b.txt"):
            with open(f"{top}/tree/{name}", "w") as f:
                f.write(name * 50)
        for kind in ("tar", "gztar", "zip"):
            for base in (None, "tree", "tree/sub"):
                made = shutil.make_archive(f"{top}/out/{kind}{len(base or '')}", kind, top if base else top + "/tree", base)
                to = f"{top}/back/{kind}{len(base or '')}"
                shutil.unpack_archive(made, to)
                print(made.replace(top, "T"), under(to))
        with tarfile.open(f"{top}/out/gztar0.tar.gz") as tar:
            print(tar.getnames())
        os.chdir(top)
        print(shutil.make_archive("here", "zip"), shutil.make_archive("dry", "tar", dry_run=True), os.path.exists("dry.tar"))
        os.chdir("/")
        for kind in ("rar", "zip"):
            try:
                shutil.unpack_archive(f"{top}/tree/a.txt", top, kind)
            except (ValueError, shutil.ReadError) as e:
                print(type(e).__name__, str(e).replace(top, "T"))
        for name in ("x.odd", "tree/a.txt"):
            try:
                shutil.unpack_archive(f"{top}/{name}")
            except shutil.ReadError as e:
                print(str(e).replace(top, "T"))
        try:
            shutil.make_archive("x", "odd")
        except ValueError as e:
            print(e)


if __name__ == "__main__":
    main()
