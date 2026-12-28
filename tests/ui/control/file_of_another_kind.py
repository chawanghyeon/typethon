import os
import tempfile


def saved(path: str) -> int:
    with open(path, "w") as f:
        f.write("before")
    with open(path, "rb") as f:
        return len(f.read())


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        print(saved(os.path.join(folder, "a.txt")))


if __name__ == "__main__":
    main()
