from collections.abc import Callable


def strip(text: str) -> str:
    return text.strip()


def depth(n: int) -> int:
    return 0 if n == 0 else 1 + _depth(n - 1)


_strip = strip
_depth = depth
clean = _strip


def twice(text: str, strip: int) -> str:
    return _strip(text) * strip


def shown(change: Callable[[str], str]) -> None:
    print(change("  b "))


def main() -> None:
    print(_strip(" a "), clean(" d "), twice(" c ", 2), _depth(3))
    shown(_strip)
    shown(clean)


if __name__ == "__main__":
    main()
