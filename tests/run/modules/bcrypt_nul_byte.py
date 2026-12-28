import bcrypt
from pwdlib.hashers.bcrypt import BcryptHasher

SALT = b"$2b$04$CCCCCCCCCCCCCCCCCCCCC."


def shown(password: bytes) -> None:
    try:
        print(password, bcrypt.hashpw(password, SALT))
    except ValueError as e:
        print(password, e)


def main() -> None:
    shown(b"")
    shown(b"ab")
    shown(b"a\x00b")
    shown(b"a\x00c")
    shown(b"\x00" * 3)
    shown(b"k" * 71 + b"\x00")
    shown(b"k" * 72)
    shown(b"k" * 73)
    stored = bcrypt.hashpw(b"a\x00b", SALT)
    print(bcrypt.checkpw(b"a\x00b", stored), bcrypt.checkpw(b"a\x00c", stored), bcrypt.checkpw(b"a", stored))
    hasher = BcryptHasher(4)
    print(hasher.verify("a\x00b", hasher.hash("a\x00b")), hasher.verify("a", stored.decode()))


if __name__ == "__main__":
    main()
