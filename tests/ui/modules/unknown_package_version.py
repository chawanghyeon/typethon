from importlib.metadata import version


def release(name: str) -> str:
    return version(name)


def main() -> None:
    print(version("no-such-package-at-all"), release("ruff"))


if __name__ == "__main__":
    main()
