import bcrypt

LETTERS = b"abcdefghijklmnopqrstuu"
COSTS = (b"04", b"4", b"0004", b"+4", b"+04", b"-4", b"", b"+", b"++4", b"4x", b"3", b"32", b"4294967300", b" 4")


def hashed(salt: bytes) -> None:
    try:
        print(salt, bcrypt.hashpw(b"pw", salt))
    except ValueError:
        print(salt, "refused")


def main() -> None:
    for prefix in (b"2a", b"2b", b"2y", b""):
        try:
            print(prefix, bcrypt.gensalt(4, prefix=prefix)[:7])
        except ValueError as e:
            print(prefix, e)
    for cost in COSTS:
        hashed(b"$2b$" + cost + b"$" + LETTERS)
    for salt in (b"", b"$2b", b"$2b$", b"$2b$4", b"$2b$4$", b"$2b$4$" + LETTERS[:21]):
        hashed(salt)
    print(bcrypt.checkpw(b"pw", bcrypt.hashpw(b"pw", b"$2b$4$" + LETTERS)))


if __name__ == "__main__":
    main()
