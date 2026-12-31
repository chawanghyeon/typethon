from typing import Literal

Unit = Literal["day", "week"]
MODE = "day"


def change() -> None:
    global MODE
    MODE = "zzz"


def a() -> Unit:
    if MODE == "day":
        change()
        return MODE
    return "week"


def b(text: str, more: list[str]) -> Unit:
    if text == "day":
        for m in more:
            u: Unit = text
            text = m
            print(u)
    if text == "day" or text == "other":
        return text
    return "day"


def c(text: str) -> Unit:
    def set_it() -> None:
        nonlocal text
        text = "zz"

    if text == "day":
        set_it()
        return text
    if text != "day":
        return text
    return "day"


def d(text: str) -> list[Unit]:
    if text == "day":
        found = [text]
        return found
    text = "week"
    return [text]


def main() -> None:
    print(a(), b("day", []), c("day"), d("day"))


if __name__ == "__main__":
    main()
