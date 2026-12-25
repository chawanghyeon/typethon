import os
import stat
import tempfile


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "a.txt")
        fd = os.open(path, os.O_CREAT | os.O_WRONLY)
        for mode in (0o600, 0o444, 0o640):
            os.fchmod(fd, mode)
            print(oct(stat.S_IMODE(os.stat(path).st_mode)))
        os.close(fd)
    try:
        os.fchmod(-1, 0o600)
    except OSError as e:
        print(e)


if __name__ == "__main__":
    main()
