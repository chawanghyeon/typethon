from _version import __commit_id__, __version__, version_tuple

limit: int
limit = 3
names: list[str]
names = ["a"]


def main() -> None:
    print(__version__, version_tuple, __commit_id__ is None, limit, names)


if __name__ == "__main__":
    main()
