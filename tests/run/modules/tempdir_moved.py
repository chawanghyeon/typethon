import os
import shutil
import tempfile


def moved_in_with() -> str:
    with tempfile.TemporaryDirectory() as home:
        with open(os.path.join(home, "a"), "w") as f:
            f.write("a")
        os.rename(home, home + ".moved")
    return home


def moved_before_cleanup() -> str:
    held = tempfile.TemporaryDirectory()
    os.rename(held.name, held.name + ".moved")
    held.cleanup()
    return held.name


def removed_and_dropped() -> str:
    held = tempfile.TemporaryDirectory()
    os.rmdir(held.name)
    return held.name


def main() -> None:
    for name in (moved_in_with(), moved_before_cleanup()):
        print(os.path.exists(name), os.listdir(name + ".moved"))
        shutil.rmtree(name + ".moved")
    print(os.path.exists(removed_and_dropped()))
    try:
        shutil.rmtree(os.path.join(tempfile.gettempdir(), "typethon-no-such-folder"))
    except FileNotFoundError as e:
        print(type(e).__name__)


if __name__ == "__main__":
    main()
