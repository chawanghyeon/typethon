from passlib.context import CryptContext

context = CryptContext(schemes=["md5_crypt", "bcrypt"], deprecated="auto")


def main() -> None:
    print(context.hash("pw"))


if __name__ == "__main__":
    main()
