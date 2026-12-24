import difflib
import ipaddress
from itertools import tee
from tempfile import NamedTemporaryFile


def numbers() -> list[int]:
    return [1, 2]


def main(mode: str = "w+") -> None:
    with NamedTemporaryFile(mode) as f:
        f.write("x")
    with NamedTemporaryFile("w+", encoding="utf-16") as g:
        g.write("x")
    both = tee(numbers())
    print(both, difflib.HtmlDiff())
    print(ipaddress.ip_address("1.1.1.1").is_private)


if __name__ == "__main__":
    main()
