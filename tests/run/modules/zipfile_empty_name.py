import io
import zipfile


def stored(name: str) -> list[str]:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        z.writestr("a.txt", "one")
        try:
            z.writestr(name, "")
        except IndexError as e:
            print("IndexError", e)
    with zipfile.ZipFile(buffer) as z:
        return z.namelist()


def stored_info(name: str) -> list[str]:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        z.writestr(zipfile.ZipInfo(name), "two")
        return z.namelist()


def main() -> None:
    for name in ["", "\x00cut", "folder/", "b.txt"]:
        print(repr(name), stored(name), stored_info(name))


if __name__ == "__main__":
    main()
