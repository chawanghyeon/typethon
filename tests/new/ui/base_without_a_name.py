def made() -> int:
    return 1


class C(made()):
    A = 1


def main() -> None:
    print(C.A)


if __name__ == "__main__":
    main()
