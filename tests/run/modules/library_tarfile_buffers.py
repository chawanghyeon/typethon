import io
import os
import tarfile
import tempfile


def build(files: dict[str, bytes], mode: str) -> bytes:
    buffer = io.BytesIO()
    if mode == "gz":
        with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
            for name, data in files.items():
                info = tarfile.TarInfo(name)
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))
    else:
        with tarfile.open(fileobj=buffer, mode="w") as tar:
            for name, data in files.items():
                info = tarfile.TarInfo(name=name)
                info.size = len(data)
                tar.addfile(tarinfo=info, fileobj=io.BytesIO(data))
    return buffer.getvalue()


def contents(data: bytes) -> dict[str, bytes]:
    found: dict[str, bytes] = {}
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:*") as tar:
        for member in tar.getmembers():
            f = tar.extractfile(member)
            if f is not None:
                found[member.name] = f.read()
    return found


def main() -> None:
    files = {"a.txt": b"alpha", "b/c.bin": bytes(range(256)) * 3, "empty": b""}
    raw = build(files, "tar")
    print(len(raw), raw[:5], raw[257:265], raw[148:156], raw[512:517])
    print(contents(raw) == files, contents(build(files, "gz")) == files)
    print(tarfile.is_tarfile(io.BytesIO(raw)), tarfile.is_tarfile(io.BytesIO(b"no archive at all")))
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "one.tar.gz")
        with open(path, "wb") as f, tarfile.open(fileobj=f, mode="w:gz") as tar:
            tar.addfile(tarfile.TarInfo("nothing"))
        with open(path, "rb") as f, tarfile.open(fileobj=f) as tar:
            print(tar.getnames(), str(tar.name).rpartition("/")[2])
        with open(path, "rb") as f:
            head = f.read()
        print(head[3], head[10:18])
    with tarfile.open(name="given", fileobj=io.BytesIO(raw)) as tar:
        print(str(tar.name).rpartition("/")[2])
    with tarfile.open(fileobj=io.BytesIO(raw)) as tar:
        print(tar.name)


if __name__ == "__main__":
    main()
