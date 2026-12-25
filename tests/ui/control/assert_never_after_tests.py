from typing import Literal, assert_never


def shown(kind: Literal["text", "csv"], short: bool) -> str:
    if short:
        if kind == "text":
            return "p"
        elif kind == "csv":
            return "r"
        else:
            assert_never(kind)
    if kind == "text":
        return "plain"
    elif kind == "csv":
        return "rows"
    else:
        assert_never(kind)


def main() -> None:
    print(shown("text", True))


if __name__ == "__main__":
    main()
