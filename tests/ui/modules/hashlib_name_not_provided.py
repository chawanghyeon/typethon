import hashlib


def main() -> None:
    print(hashlib.sha3_256(b"abc").hexdigest())


if __name__ == "__main__":
    main()
