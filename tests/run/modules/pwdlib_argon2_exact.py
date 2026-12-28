from pwdlib import PasswordHash
from pwdlib.exceptions import HashVerificationError, UnknownHashError
from pwdlib.hashers.argon2 import Argon2Hasher

HEAD = "$argon2id$v=19$m=65536,t=2,p=1$"
SALT = "c29tZXNhbHQ"
TAG = "CTFhFdXPJO1aFaMaO6Mm5c8y7cJHAph8ArZWb2GRPP"


def tried(hasher: PasswordHash, name: str, stored: str) -> None:
    try:
        print(name, hasher.verify("password", stored))
    except HashVerificationError:
        print(name, "broken")
    except UnknownHashError:
        print(name, "unknown")


def main() -> None:
    hasher = PasswordHash((Argon2Hasher(),))
    tried(hasher, "exact", f"{HEAD}{SALT}${TAG}c")
    tried(hasher, "loose last letter", f"{HEAD}{SALT}${TAG}d")
    tried(hasher, "loose salt", f"{HEAD}c29tZXNhbHR${TAG}c")
    tried(hasher, "padded salt", f"{HEAD}{SALT}=${TAG}c")
    tried(hasher, "padded tag", f"{HEAD}{SALT}${TAG}c=")
    tried(hasher, "zero before a cost", f"$argon2id$v=19$m=065536,t=2,p=1${SALT}${TAG}c")
    tried(hasher, "zero before the version", f"$argon2id$v=019$m=65536,t=2,p=1${SALT}${TAG}c")


if __name__ == "__main__":
    main()
