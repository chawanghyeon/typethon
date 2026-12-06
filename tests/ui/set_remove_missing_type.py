def f() -> None:
    s = {1, 2}
    s.discard("a")


def main() -> None:
    f()


if __name__ == "__main__":
    main()
