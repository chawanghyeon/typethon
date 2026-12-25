from importlib.resources import files


def text() -> str:
    return files("app").joinpath("a.txt").read_text()
