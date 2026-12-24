import os, stat  # noqa: E401, I001
from stat import S_IMODE, S_ISDIR, filemode

MODES = (0o100644, 0o040755, 0o120777, 0o104755, 0o102644, 0o041777, 0o010600)


def main() -> None:
    for mode in MODES:
        kinds = (stat.S_ISREG(mode), S_ISDIR(mode), stat.S_ISLNK(mode), stat.S_ISFIFO(mode))
        print(filemode(mode), S_IMODE(mode), stat.S_IFMT(mode), kinds)
    print(stat.S_IRUSR | stat.S_IWUSR, stat.S_IXOTH, stat.ST_SIZE)
    print(S_ISDIR(os.stat(os.curdir).st_mode), stat.S_ISREG(os.stat(os.pardir).st_mode))


if __name__ == "__main__":
    main()
