import io
import os
import tarfile
import tempfile
import zlib
from tarfile import TarInfo


def shown(info: TarInfo) -> str:
    return f"{info.name!r} {info.size} {info.mtime} {info.mode:o} {info.type!r} {info.linkname!r} {info.uid} {info.gid} {info.uname!r} {info.gname!r} {info.offset} {info.offset_data} {info.devmajor} {info.devminor} {info.chksum} {info.pax_headers}"


def tried(data: bytes, mode: str) -> str:
    try:
        with tarfile.open(fileobj=io.BytesIO(data), mode=mode) as tar:
            out: list[str] = []
            for info in tar:
                f = tar.extractfile(info)
                out.append(f"{shown(info)} {None if f is None else zlib.crc32(f.read())}")
            return "\n".join(out)
    except (tarfile.TarError, EOFError, KeyError, ValueError, OSError, zlib.error) as e:
        return f"{type(e).__name__} {e}"


def made(format: int) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w", format=format, pax_headers={"comment": "hi"}) as tar:
        one = TarInfo("dir")
        one.type = tarfile.DIRTYPE
        one.mode = 0o755
        tar.addfile(one)
        two = TarInfo("dir/a.txt")
        two.size = 700
        two.mtime = 1700000000
        two.uname = "me"
        two.gname = "us"
        two.uid = 501
        tar.addfile(two, io.BytesIO(b"a" * 700))
        three = TarInfo("dir/" + "long" * 30 + "/" + "name" * 20)
        three.size = 5
        tar.addfile(three, io.BytesIO(b"hello"))
        four = TarInfo("link")
        four.type = tarfile.SYMTYPE
        four.linkname = "dir/a.txt"
        tar.addfile(four)
        five = TarInfo("hard")
        five.type = tarfile.LNKTYPE
        five.linkname = "dir/a.txt"
        tar.addfile(five)
        six = TarInfo("dev")
        six.type = tarfile.CHRTYPE
        six.devmajor = 3
        six.devminor = 9
        tar.addfile(six)
        if format != tarfile.USTAR_FORMAT:
            seven = TarInfo("big-uid")
            seven.uid = 8**7 + 5
            seven.linkname = "l" * 130
            seven.type = tarfile.SYMTYPE
            tar.addfile(seven)
            if format == tarfile.PAX_FORMAT:
                eight = TarInfo("가나.txt")
                eight.mtime = 12.75
                eight.size = 2
                eight.pax_headers = {"vendor.x": "값"}
                tar.addfile(eight, io.BytesIO(b"ok"))
    return buffer.getvalue()


def refusals() -> None:
    for name, size, link in [("n" * 120, 0, ""), ("ok", 8**11, ""), ("ok", 0, "l" * 120)]:
        info = TarInfo(name)
        info.size = size
        info.linkname = link
        for format in (0, 1, 2, 7):
            try:
                print(format, zlib.crc32(info.tobuf(format)))
            except ValueError as e:
                print(format, e)


def files(folder: str) -> None:
    source = os.path.join(folder, "src")
    os.makedirs(os.path.join(source, "sub/deep"))
    with open(os.path.join(source, "a.txt"), "w") as f:
        f.write("alpha" * 1000)
    os.chmod(os.path.join(source, "a.txt"), 0o755)
    with open(os.path.join(source, "sub/b.txt"), "w") as f:
        f.write("beta")
    os.symlink("sub/b.txt", os.path.join(source, "s"))
    os.link(os.path.join(source, "a.txt"), os.path.join(source, "z"))
    os.utime(os.path.join(source, "a.txt"), (1600000000, 1600000000))
    for mode, name in [("w", "x.tar"), ("w:gz", "x.tgz"), ("w|", "y.tar"), ("w|gz", "y.tgz")]:
        path = os.path.join(folder, name)
        with tarfile.open(path, mode) as tar:
            tar.add(source, "top")
            print(tar.getnames(), tar.mode, tar.name == path)
        for how in ("r", "r:*", "r|*"):
            with tarfile.open(path, how) as tar:
                print(how, [(i.name, i.size, i.type, i.linkname, oct(i.mode)) for i in tar])
        out = os.path.join(folder, "out-" + name)
        with tarfile.open(path) as tar:
            tar.extractall(out)
        for base, names, leaves in os.walk(out):
            names.sort()
            for leaf in sorted(names + leaves):
                at = os.path.join(base, leaf)
                st = os.lstat(at)
                print(os.path.relpath(at, out), oct(st.st_mode), st.st_nlink if not os.path.isdir(at) else 0, int(st.st_mtime) if leaf == "a.txt" else 0)
    plain = os.path.join(folder, "x.tar")
    with tarfile.open(plain, "a") as tar:
        late = TarInfo("late")
        late.size = 4
        tar.addfile(late, io.BytesIO(b"late"))
    with tarfile.open(plain) as tar:
        h = tar.extractfile("late")
        if h is not None:
            print(h.read(2), h.tell(), h.seek(0), h.read(), h.seekable())
        g = tar.extractfile("top/s")
        print(None if g is None else g.read())
        print(tar.extractfile("top/sub"))
        for filter in ("tar", "fully_trusted", "data"):
            to = os.path.join(folder, filter)
            tar.extract("top/a.txt", to, filter=filter)
            print(filter, oct(os.stat(os.path.join(to, "top/a.txt")).st_mode))
        try:
            tar.extract("none")
        except KeyError as e:
            print(e)
        try:
            tar.extractall(folder, filter="odd")
        except ValueError as e:
            print(e)


def evil(folder: str) -> None:
    cases = [
        ("../up", tarfile.REGTYPE, ""),
        ("/abs", tarfile.REGTYPE, ""),
        ("l", tarfile.SYMTYPE, "../../x"),
        ("l", tarfile.SYMTYPE, "/etc"),
        ("h", tarfile.LNKTYPE, "../x"),
        ("h", tarfile.LNKTYPE, "none"),
        ("d", tarfile.CHRTYPE, ""),
        ("a/../../b", tarfile.REGTYPE, ""),
        ("p", tarfile.FIFOTYPE, ""),
        (".", tarfile.SYMTYPE, "."),
    ]
    for at, (name, kind, link) in enumerate(cases):
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode="w") as tar:
            info = TarInfo(name)
            info.type = kind
            info.linkname = link
            tar.addfile(info)
        for filter in ("data", "tar"):
            to = os.path.join(folder, f"e{at}{filter}")
            os.mkdir(to)
            with tarfile.open(fileobj=io.BytesIO(buffer.getvalue())) as tar:
                try:
                    tar.extractall(to, filter=filter)
                    print(at, filter, sorted(os.listdir(to)))
                except (tarfile.TarError, KeyError, OSError, RecursionError) as e:
                    print(at, filter, type(e).__name__, str(e).replace(os.path.realpath(folder), "F").replace(folder, "F"))


def main() -> None:
    for format in (tarfile.USTAR_FORMAT, tarfile.GNU_FORMAT, tarfile.PAX_FORMAT):
        try:
            data = made(format)
        except ValueError as e:
            print(format, e)
            continue
        print(format, len(data), zlib.crc32(data))
        print(tried(data, "r:"))
        for at in range(0, len(data), 331):
            hurt = data[:at] + bytes([data[at] ^ 21]) + data[at + 1 :]
            print(format, at, zlib.crc32(tried(hurt, "r:").encode()), tried(hurt, "r:")[:60])
        for at in range(0, len(data), 909):
            print(format, "cut", at, tried(data[:at], "r:")[:90].split("\n"))
    refusals()
    with tempfile.TemporaryDirectory() as folder:
        files(folder)
        evil(folder)
    print(tarfile.is_tarfile(io.BytesIO(made(1))), tarfile.is_tarfile(io.BytesIO(b"x" * 600)))
    with tarfile.open(fileobj=io.BytesIO(made(2))) as tar:
        tar.list(False)
        print(tar.getmember("dir/").name, tar.pax_headers, tar.next() is None)


if __name__ == "__main__":
    main()
