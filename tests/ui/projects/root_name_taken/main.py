import util


def helper() -> int:
    return 1


def main() -> None:
    print(util.run() + helper())


if __name__ == "__main__":
    main()
