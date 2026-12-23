import os


def main() -> None:
    held = os.environ
    os.environ.update({"A": "b"})
    print(len(held))


if __name__ == "__main__":
    main()
