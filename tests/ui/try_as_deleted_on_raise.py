def f() -> None:
    e = [1, 2, 3]
    try:
        try:
            raise ValueError("x")
        except ValueError as e:
            raise KeyError("y")
    except KeyError:
        print(e)


def main() -> None:
    f()


if __name__ == "__main__":
    main()
