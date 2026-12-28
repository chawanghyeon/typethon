import bcrypt
from pwdlib import PasswordHash
from pwdlib.exceptions import UnknownHashError
from pwdlib.hashers.bcrypt import BcryptHasher

REST = "$05$CCCCCCCCCCCCCCCCCCCCC.E5YPO9kmyuRGyh0XouQYb4YMJKvyOeW"


def main() -> None:
    hasher = PasswordHash((BcryptHasher(),))
    for prefix in ["2a", "2b", "2y", "2x", "2c"]:
        stored = f"${prefix}{REST}"
        try:
            print(prefix, hasher.verify("U*U", stored), hasher.verify("U*V", stored))
        except UnknownHashError:
            print(prefix, "unknown")
        try:
            print(prefix, bcrypt.checkpw(b"U*U", stored.encode()))
            print(bcrypt.hashpw(b"U*U", stored[:29].encode()))
        except ValueError as e:
            print(prefix, e)


if __name__ == "__main__":
    main()
