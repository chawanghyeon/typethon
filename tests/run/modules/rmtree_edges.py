import os
import shutil
import tempfile


def removed(path: str, ignore: bool) -> str:
    try:
        shutil.rmtree(path, ignore_errors=ignore)
    except (OSError, ValueError) as e:
        return f"{type(e).__name__} {e}"
    return "fine"


def main() -> None:
    with tempfile.TemporaryDirectory() as base:
        os.chdir(base)
        print("nul, ignored:", removed("a\x00b", True))
        print("nul:", removed("a\x00b", False))
        with open("closed", "w") as f:
            f.write("x")
        os.chmod("closed", 0)
        print("unreadable file:", removed("closed", False))
        os.mkdir("shut")
        os.symlink("shut", "link")
        os.chmod("shut", 0)
        print("link to an unreadable folder:", removed("link", False))
        os.chmod("shut", 0o700)
        os.makedirs("tree/inner")
        with open("tree/inner/f", "w") as f:
            f.write("x")
        os.chmod("tree/inner", 0o500)
        print("trailing slash:", removed("tree/", False))
        os.chmod("tree/inner", 0o700)
        os.mkdir("here")
        os.chdir("here")
        print("dot:", removed(".", False))
        os.chdir("/")


if __name__ == "__main__":
    main()
