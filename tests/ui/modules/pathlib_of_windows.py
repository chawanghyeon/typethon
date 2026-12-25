from pathlib import PureWindowsPath


def main() -> None:
    print(PureWindowsPath("a\\b").name)


if __name__ == "__main__":
    main()
