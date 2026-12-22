from base64 import b32encode


def main() -> None:
    print(b32encode(b"abc"))


if __name__ == "__main__":
    main()
