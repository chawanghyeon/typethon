import copy
import hashlib
import io
import os
import tarfile
import tempfile
from tarfile import TarFile, TarInfo

from typethon import inout, own

STAMP = 1700000000


def plain(name: str, size: int) -> TarInfo:
    info = tarfile.TarInfo(name)
    info.size = size
    info.mtime = STAMP
    return info


def fill(tar: inout[TarFile]) -> None:
    text = b"alpha\nbeta\n"
    tar.addfile(plain("a.txt", len(text)), io.BytesIO(text))
    folder = plain("dir", 0)
    folder.type = tarfile.DIRTYPE
    folder.mode = 0o755
    tar.addfile(folder)
    body = b"spam " * 500
    owned = plain("dir/b.txt", len(body))
    owned.uname, owned.gname = "ann", "staff"
    owned.uid, owned.gid = 501, 20
    owned.mode = 0o640
    tar.addfile(owned, io.BytesIO(body))
    soft = plain("dir/soft", 0)
    soft.type = tarfile.SYMTYPE
    soft.linkname = "b.txt"
    tar.addfile(soft)
    hard = plain("hard.txt", 0)
    hard.type = tarfile.LNKTYPE
    hard.linkname = "a.txt"
    tar.addfile(hard)
    tar.addfile(plain("long/" * 40 + "end.txt", 3), io.BytesIO(b"end"))
    tar.addfile(plain("\ud55c\uae00-caf\u00e9.txt", 2), io.BytesIO(b"hi"))
    later = plain("later.txt", 0)
    later.mtime = 1700000000.25
    later.uid = 3000000
    later.pax_headers = {"comment": "a note"}
    tar.addfile(later)


def show(path: str) -> None:
    with tarfile.open(path) as tar:
        print(tar.mode, len(tar.getmembers()), tar.getnames())
        for m in tar:
            print(m.name, m.size, m.mode, m.mtime, m.uid, m.gid, m.uname, m.gname, m.type, m.linkname)
            print(m.isfile(), m.isreg(), m.isdir(), m.issym(), m.islnk(), m.isdev(), m.offset, m.offset_data)
            print(m.pax_headers, m.chksum, m.path == m.name)
            f = tar.extractfile(m)
            if f is not None:
                print(len(f.read()))
        f = tar.extractfile("dir/soft")
        assert f is not None
        print(f.read(9), f.tell(), f.seek(0))
        f = tar.extractfile("a.txt")
        assert f is not None
        for line in f:
            print(line)
        print(tar.getmember("dir/").isdir())
        tar.list()
        tar.list(verbose=False)


def tree(folder: str) -> None:
    for name in sorted(os.listdir(folder)):
        path = os.path.join(folder, name)
        mode = oct(os.stat(path).st_mode & 0o777)
        print(name, os.path.isdir(path), os.path.islink(path), mode, int(os.path.getmtime(path)) == STAMP)


def unpack(path: str, folder: str) -> None:
    with tarfile.open(path, "r:gz") as tar:
        out = os.path.join(folder, "out")
        tar.extractall(out, filter="data")
        tree(out)
        tree(os.path.join(out, "dir"))
        with open(os.path.join(out, "hard.txt")) as f:
            print(f.read())
        kept = os.path.join(folder, "kept")
        chosen = [copy.deepcopy(m) for m in tar if m.name.endswith("b.txt")]
        tar.extractall(path=kept, members=chosen, filter=tarfile.data_filter)
        print(os.listdir(kept), os.listdir(os.path.join(kept, "dir")))
        one = os.path.join(folder, "one")
        tar.extract("a.txt", one, filter="tar")
        tar.extract(tar.getmember("later.txt"), path=one, filter="fully_trusted")
        tree(one)


def reset(info: own[TarInfo]) -> TarInfo | None:
    if info.name.endswith(".pyc"):
        return None
    info.uid = info.gid = 0
    info.uname = info.gname = "root"
    info.mtime = 0
    return info


def from_disk(folder: str) -> None:
    source = os.path.join(folder, "source")
    os.makedirs(os.path.join(source, "inner"))
    for name in ("one.txt", "two.pyc", "inner/three.txt"):
        with open(os.path.join(source, name), "w") as f:
            f.write(name * 3)
        os.chmod(os.path.join(source, name), 0o644)
    os.chmod(source, 0o755)
    os.chmod(os.path.join(source, "inner"), 0o755)
    os.symlink("one.txt", os.path.join(source, "soft"))
    os.link(os.path.join(source, "one.txt"), os.path.join(source, "twin"))
    path = os.path.join(folder, "disk.tar")
    with tarfile.open(path, "x") as tar:
        tar.add(source, arcname="top", filter=reset)
        tar.add(os.path.join(source, "one.txt"), "alone.txt", recursive=False, filter=reset)
        made = tar.gettarinfo(os.path.join(source, "one.txt"), arcname="made.txt")
        print(made.name, made.size, made.type, made.isreg())
        print([(m.name, m.type, m.size, m.linkname) for m in tar.getmembers()])
    print(os.path.getsize(path), tarfile.is_tarfile(path), tarfile.is_tarfile(os.path.join(source, "one.txt")))
    with TarFile.open(path) as tar:
        print([(m.name, m.mtime, m.uid, m.uname) for m in tar if not m.issym()])


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "made.tar")
        with tarfile.open(path, "w") as tar:
            print(tar.mode, tar.name == os.path.abspath(path))
            fill(tar)
        with open(path, "rb") as f:
            data = f.read()
        print(len(data), hashlib.sha256(data).hexdigest())
        show(path)
        packed = os.path.join(folder, "made.tar.gz")
        with tarfile.open(packed, "w:gz", compresslevel=6) as tar:
            fill(tar)
        with tarfile.open(packed) as tar:
            print(len(tar.getnames()))
        unpack(packed, folder)
        from_disk(folder)


if __name__ == "__main__":
    main()
