import os
from time import clock_gettime, monotonic


def main() -> None:
    clock_gettime(0)
    print(monotonic(), os.getlogin, os.cpu_affinity())


if __name__ == "__main__":
    main()
