import http.server
import os
import posixpath
from http.server import HTTPStatus  # type: ignore
from posixpath import basename, splitext

LINK = f"/tmp/typethon_posixpath_{os.getpid()}"


def cleaned(raw: str) -> str:
    return posixpath.normpath(posixpath.join("/srv", raw.lstrip("/")))


def main() -> None:
    print(cleaned("/a/../b//c"), cleaned("x/./y"), posixpath.dirname("/a/b"))
    print(basename("/a/b.txt"), splitext("b.tar.gz"), posixpath.isabs("a"))
    print(HTTPStatus.NOT_FOUND.phrase, http.server.HTTPStatus.OK == 200)  # type: ignore
    os.symlink("/tmp", LINK, target_is_directory=True)
    print(os.readlink(LINK))
    os.unlink(LINK)


if __name__ == "__main__":
    main()
