def bump() -> None:
    global MISSING
    MISSING += 1


def main() -> None:
    bump()


if __name__ == "__main__":
    main()
