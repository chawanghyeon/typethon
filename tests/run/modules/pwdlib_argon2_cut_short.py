from pwdlib import PasswordHash
from pwdlib.exceptions import HashVerificationError, UnknownHashError
from pwdlib.hashers.argon2 import Argon2Hasher


def tried(hasher: PasswordHash, stored: str) -> None:
    try:
        print(stored, hasher.verify("password", stored))
    except UnknownHashError:
        print(stored, "unknown")


def main() -> None:
    hasher = PasswordHash.recommended()
    alone = Argon2Hasher()
    for stored in ("$argon2id", "$argon2id$v=19", "$argon2id$v=19$", "$argon2id$v=19$m=65536", "$argon2id$m=65536"):
        tried(hasher, stored)
        print(alone.identify(stored))
        try:
            print(alone.verify("password", stored))
        except HashVerificationError:
            print("broken")


if __name__ == "__main__":
    main()
