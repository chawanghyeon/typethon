import os
import subprocess
import sys
import tempfile

KEPT = tempfile.TemporaryDirectory(prefix="kept")


class Box:
    def __init__(self) -> None:
        self.dir: tempfile.TemporaryDirectory = tempfile.TemporaryDirectory()


def dropped() -> str:
    box = Box()
    with open(os.path.join(box.dir.name, "f"), "w") as f:
        f.write("x")
    return box.dir.name


def made_again() -> str:
    held = tempfile.TemporaryDirectory()
    held.cleanup()
    os.mkdir(held.name)
    return held.name


def locked() -> None:
    held = tempfile.TemporaryDirectory()
    path = held.name + "/f"
    with open(path, "w") as f:
        f.write("x")
    if sys.platform == "darwin":
        subprocess.run(["chflags", "uchg", path], check=True)
    held.cleanup()
    print("cleaned", not os.path.exists(held.name))


def main() -> None:
    print(os.path.exists(dropped()))
    name = made_again()
    print(os.path.exists(name))
    os.rmdir(name)
    with tempfile.TemporaryDirectory() as inner:
        print(os.path.isdir(inner))
    print(os.path.exists(inner), os.path.isdir(KEPT.name))
    locked()


if __name__ == "__main__":
    main()
