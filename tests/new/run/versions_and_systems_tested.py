import sys
from sys import platform, version_info

NEW = version_info >= (3, 11)
WINDOWS = platform.startswith("win")
if NEW and not WINDOWS:
    KIND = "new"
elif WINDOWS:
    KIND = "win"
else:
    KIND = "old"

try:
    from typing import Self
    import math
except ImportError:
    math = None
else:
    PI = math.pi


def pick(n: int) -> str:
    if sys.version_info[0] == 2:
        return unicode(n)
    if sys.version_info[:2] >= (3, 8):
        return "a"
    return "b"


def mixed(n: int) -> str:
    if n > 3:
        return "big"
    elif sys.platform in ("win32", "cygwin"):
        return winreg.name()
    elif n > 1:
        return "mid"
    return "small"


class Box:
    def me(self) -> Self:
        if sys.version_info.major < 3:
            pass
        return Box()


def main() -> None:
    print(KIND, round(PI, 3), pick(1), mixed(1), mixed(2), mixed(5))
    sys_ = "x"
    if sys.byteorder == "little":
        print(sys_)
    if sys.implementation.name != "cpython":
        import nothing


if __name__ == "__main__":
    main()
