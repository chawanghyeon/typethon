def scratch() -> int:
    import tempfile

    with tempfile.TemporaryDirectory() as folder:
        return len(folder)


def main() -> None:
    from math import sqrt

    print(scratch() > 0, sqrt(4.0))


if __name__ == "__main__":
    main()
