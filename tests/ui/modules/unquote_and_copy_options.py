import shutil
from urllib.parse import unquote


def size() -> int:
    return 1024


def main() -> None:
    with open("a.bin", "rb") as source, open("b.bin", "wb") as target:
        shutil.copyfileobj(source, target, length=size())
    print(unquote("%FF", errors="surrogateescape"))


if __name__ == "__main__":
    main()
