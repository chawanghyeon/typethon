from collections.abc import Callable
from dataclasses import dataclass


def loud(text: str) -> str:
    return text.upper()


def quiet(text: str) -> str:
    return text.lower()


def shown(text: str, style: Callable[[str], str] = loud) -> str:
    return style(text)


def logged(text: str, log: Callable[[str], None] = print) -> None:
    log(f"[{text}]")


def count(text: str, *, measure: Callable[[str], int] = len) -> int:
    loud = 1
    return measure(text) + loud


@dataclass
class Job:
    name: str

    def run(self, style: Callable[[str], str] = quiet) -> str:
        return style(self.name)


def main() -> None:
    print(shown("Abc"), shown("Abc", quiet))
    logged("one")
    lines: list[str] = []
    logged("two", lines.append)
    print(lines, count("four"), Job("Name").run(), Job("Name").run(loud))
    for up in (True, False):
        print((loud if up else quiet)("Mixed"))


if __name__ == "__main__":
    main()
