def f() -> None:
    raise GeneratorExit


def main() -> None:
    f()


if __name__ == "__main__":
    main()
