import os


def main() -> None:
    held = os.environ
    os.environ.clear()
    print(len(held))


if __name__ == "__main__":
    main()
