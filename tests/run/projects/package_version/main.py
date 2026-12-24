from tool import __version__
from tool.about import about, pytest_version


def main() -> None:
    print(__version__, pytest_version())
    print(about())


if __name__ == "__main__":
    main()
