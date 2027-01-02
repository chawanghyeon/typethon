import os
from os import PathLike


class Place:
    def __init__(self, text: str) -> None:
        self.text: str = text

    def __fspath__(self) -> str:
        return self.text


def shown(p: str | os.PathLike[str]) -> str:
    return os.fspath(p)


def bare(p: PathLike) -> str:
    return os.path.basename(p)


def main() -> None:
    here = Place("/tmp/typethon_path_like.txt")
    with open(here, "w") as f:
        f.write("abc\n")
    with open(here, "rb") as g:
        print(g.read())
    print(shown(here), shown("x"), bare(here), os.path.exists(here), os.path.join(here, "b"))
    os.remove(here)
    try:
        os.stat(here)
    except OSError as e:
        print(e)


if __name__ == "__main__":
    main()
