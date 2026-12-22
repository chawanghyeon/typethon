import hmac


def sign(name: str) -> str:
    return hmac.new(b"key", b"msg", name).hexdigest()


def main() -> None:
    print(sign("sha256"))


if __name__ == "__main__":
    main()
