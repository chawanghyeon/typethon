import os
from time import monotonic, tzset


def main() -> None:
    tzset()
    print(monotonic(), os.getlogin, os.cpu_affinity())


if __name__ == "__main__":
    main()
