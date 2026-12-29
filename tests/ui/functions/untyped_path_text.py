from pathlib import Path


def extension(name):
    return Path(name).suffix


def both(folder):
    return Path(folder).name


if __name__ == "__main__":
    print(both("a"), both(Path("b/c")))
