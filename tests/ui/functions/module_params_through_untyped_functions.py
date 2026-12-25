from pathlib import Path


class Point:
    def __init__(self, x: int) -> None:
        self.x: int = x


def suffix(path):
    return path.suffix if path.exists() else ""


def config(root: str) -> Path:
    return Path(root) / "config.toml"


def twice(text, times):
    return text.upper() * times


def shout(word):
    return twice(word, 2)


def greet(names):
    for name in names:
        print(shout(name))


def beside(folder):
    return folder / "notes.txt"


def across(point) -> None:
    print(point.x)


def chosen(value, kinds: list[str]) -> str:
    return value if value in kinds else kinds[0]


def dated(day) -> str:
    return f"{day:%Y-%m-%d}"
