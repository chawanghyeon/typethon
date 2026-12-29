import os


def main() -> None:
    os.environ["NAME"] = "x"
    from shop import total

    print(total([1, 2]))


if __name__ == "__main__":
    main()
