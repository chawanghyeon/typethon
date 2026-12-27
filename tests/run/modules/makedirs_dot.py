import os
import tempfile


def made(path: str, again: bool) -> str:
    try:
        os.makedirs(path, exist_ok=again)
    except OSError as e:
        return f"{type(e).__name__} {e.filename}"
    return "made"


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        os.chdir(folder)
        for path in ("a/b/.", "c/./d", "e//f//", "g/../h", "a/b", "i/././", "."):
            print(path, made(path, False), made(path, False), made(path, True))
        print(sorted(os.listdir(".")), os.path.isdir("a/b"), os.path.isdir("i"))
        os.chdir("/")


if __name__ == "__main__":
    main()
