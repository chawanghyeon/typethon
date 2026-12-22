COUNT = 0


def bump() -> int:
    print(COUNT)
    global COUNT
    COUNT += 1
    return COUNT


def main() -> None:
    print(bump())


if __name__ == "__main__":
    main()
