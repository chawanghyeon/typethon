import io
import zipfile
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

STAMP = (2024, 1, 2, 3, 4, 6)


def member(name: str) -> ZipInfo:
    info = ZipInfo(name, STAMP)
    info.compress_type = ZIP_DEFLATED
    return info


def main() -> None:
    buffer = io.BytesIO()
    try:
        with ZipFile(buffer, "w") as z:
            z.writestr(member("stored.txt"), "kept", compresslevel=1)
            try:
                z.writestr(member("a.txt"), "text", compresslevel=10)
            except ValueError as e:
                print("level", e)
            try:
                z.writestr(member("b.txt"), "text")
            except ValueError as e:
                print("write", e)
            try:
                print(z.read("stored.txt"))
            except ValueError as e:
                print("read", e)
            print(z.namelist())
    except ValueError as e:
        print("close", e)
    print(zipfile.is_zipfile(buffer))


if __name__ == "__main__":
    main()
