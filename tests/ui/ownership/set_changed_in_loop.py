def f() -> None:
    s = {1, 2}
    for x in s:
        s.add(x + 10)


def main() -> None:
    f()


if __name__ == "__main__":
    main()
