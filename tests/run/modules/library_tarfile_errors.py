import io
import os
import tarfile
import tempfile


def member(name: str, kind: bytes, linkname: str) -> tarfile.TarInfo:
    info = tarfile.TarInfo(name)
    info.type = kind
    info.linkname = linkname
    return info


def archive(name: str, kind: bytes, linkname: str) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as tar:
        tar.addfile(member(name, kind, linkname))
    return buffer.getvalue()


def opened(data: bytes, mode: str, path: str) -> None:
    with open(path, "wb") as f:
        f.write(data)
    try:
        with tarfile.open(path, mode) as tar:  # type: ignore
            print(tar.getnames())
    except tarfile.ReadError as e:
        print("ReadError", e)
    except tarfile.CompressionError as e:
        print("CompressionError", e)
    except ValueError as e:
        print("ValueError", e)


def rejected(data: bytes, folder: str, trust: str) -> None:
    out = os.path.join(os.path.realpath(folder), "out")
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        try:
            tar.extractall(out, filter=trust)  # type: ignore
            print("extracted", sorted(os.listdir(out)))
        except tarfile.FilterError as e:
            print(type(e).__name__, str(e).replace(os.path.dirname(out), "DIR"))
        except (KeyError, ValueError) as e:
            print(type(e).__name__, e)


def missing(data: bytes) -> None:
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        try:
            tar.getmember("nothing")
        except KeyError as e:
            print("KeyError", e)
        try:
            tar.extractfile("name")
        except KeyError as e:
            print("KeyError", e)
        try:
            tar.addfile(tarfile.TarInfo("x"))
        except OSError as e:
            print("OSError", e)
    try:
        tar.getmembers()
    except OSError as e:
        print("OSError", e)


def blocked(names: list[str], folder: str) -> None:
    out = os.path.join(os.path.realpath(folder), "blocked")
    os.mkdir(out)
    os.symlink("turn", os.path.join(out, "turn"))
    with open(os.path.join(out, "plain"), "w") as f:
        f.write("text")
    for name in names:
        with tarfile.open(fileobj=io.BytesIO(archive(name, tarfile.REGTYPE, ""))) as tar:
            try:
                tar.extractall(out, filter="data")
                print("extracted", name)
            except OSError as e:
                print(type(e).__name__, str(e).replace(out, "OUT"))


def main() -> None:
    soft, hard = tarfile.SYMTYPE, tarfile.LNKTYPE
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "x.tar")
        good = archive("name", tarfile.REGTYPE, "")
        for data in (b"", b"short", b"x" * 1024, good[:512], good, bytes(1024)):
            for mode in ("r", "r:", "r:gz"):
                opened(data, mode, path)
        for mode in ("r:foo", "q", "q:", "q:gz"):
            opened(good, mode, path)
        for trust in ("data", "tar", "unknown"):
            rejected(archive("../up", tarfile.REGTYPE, ""), folder, trust)
        rejected(archive("abs", soft, "/etc/passwd"), folder, "data")
        rejected(archive("up", soft, "../../up"), folder, "data")
        rejected(archive("up", hard, "../../up"), folder, "data")
        rejected(archive("fifo", tarfile.FIFOTYPE, ""), folder, "data")
        rejected(archive("lost", hard, "nothing"), folder, "data")
        rejected(archive("/rooted", tarfile.REGTYPE, ""), folder, "data")
        rejected(archive("soft", soft, "rooted"), folder, "data")
        blocked(["turn/x", "plain/x", "plain"], folder)
        missing(archive("name", soft, "nothing"))


if __name__ == "__main__":
    main()
