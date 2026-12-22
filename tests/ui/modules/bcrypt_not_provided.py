import bcrypt


def main() -> None:
    print(bcrypt.kdf(b"pw", b"salt", 32, 10))


if __name__ == "__main__":
    main()
