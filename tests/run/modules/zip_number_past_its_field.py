import io
import struct
import zipfile
from zipfile import ZipInfo


def main() -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        for year in (2107, 2108):
            try:
                z.writestr(ZipInfo(f"{year}.txt", (year, 1, 1, 0, 0, 0)), "text")
                print("stored", year)
            except struct.error as e:
                print("struct.error", year, e)
            except ValueError:
                print("ValueError", year)
    with zipfile.ZipFile(buffer) as z:
        print(z.namelist(), z.testzip())
    other = io.BytesIO()
    try:
        with zipfile.ZipFile(other, "w") as z:
            info = ZipInfo("wide.txt", (2024, 1, 2, 3, 4, 6))
            info.external_attr = 2**32
            z.writestr(info, "text")
    except struct.error as e:
        print("struct.error", e)


if __name__ == "__main__":
    main()
