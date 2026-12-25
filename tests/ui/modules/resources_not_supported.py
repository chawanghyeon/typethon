from importlib import resources
from importlib.resources import as_file, files


def text(package: str) -> str:
    return files(package).joinpath("a.txt").read_text()


def main() -> None:
    print(text("app"), files("no_such_package"))
    print(resources.read_text("app", "a.txt"))
    with as_file(files("json") / "a.txt") as path:
        print(path)


if __name__ == "__main__":
    main()
