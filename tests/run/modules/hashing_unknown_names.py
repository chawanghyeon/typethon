import hashlib
import hmac


def derived(name: str, rounds: int) -> None:
    try:
        print(name, hashlib.pbkdf2_hmac(name, b"password", b"salt", rounds).hex())
    except ValueError as e:
        print(name, "ValueError", e)


def digest(name: str) -> None:
    try:
        print(name, hashlib.new(name, b"text").hexdigest())
    except ValueError as e:
        print(name, "ValueError", e)


def main() -> None:
    for name in ["sha256", "nope", "sha-3000"]:
        derived(name, 1)
        digest(name)
    derived("nope", 0)
    derived("sha256", 0)


if __name__ == "__main__":
    main()
