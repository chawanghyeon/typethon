import os
import tempfile
import zipfile


def damaged(path: str) -> None:
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("x.txt", "payload")
    with open(path, "rb") as source:
        data = source.read()
    with open(path, "wb") as target:
        target.write(data.replace(b"payload", b"paYload"))


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "a.zip")
        damaged(path)
        old = os.path.join(folder, "x.txt")
        with open(old, "w") as f:
            f.write("before")
        with zipfile.ZipFile(path) as z:
            try:
                z.extract("x.txt", folder)
            except zipfile.BadZipFile as e:
                print(e)
            try:
                z.extractall(os.path.join(folder, "new"))
            except zipfile.BadZipFile as e:
                print(e)
        print(os.path.getsize(old), os.path.getsize(os.path.join(folder, "new", "x.txt")))


if __name__ == "__main__":
    main()
