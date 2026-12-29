from typing import Any


def plain(value: str) -> str:
    if hasattr(value, "replace"):
        return value.replace("a", "b")
    return value


def rows(xs: list[int], d: dict[str, int], n: int) -> None:
    print(hasattr(xs, "append"), hasattr(d, "keys"), hasattr(n, "isoformat"), hasattr(n, "bit_length"))
    print(getattr(plain("a"), "upper", None) is not None)


def main() -> None:
    print(plain("abc"))
    rows([1], {}, 2)


if __name__ == "__main__":
    main()
