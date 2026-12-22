import hashlib


def main() -> None:
    print(hashlib.blake2b(b"abc").hexdigest())


if __name__ == "__main__":
    main()
