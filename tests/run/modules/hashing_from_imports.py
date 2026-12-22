from base64 import b64decode, b64encode
from hashlib import sha1, sha256
from hmac import compare_digest
from secrets import token_hex


def digest(text: str) -> str:
    return sha256(text.encode("utf-8")).hexdigest()


def sign(key: bytes, text: str) -> str:
    return b64encode(sha1(key + text.encode("utf-8")).digest()).decode("ascii")


def main() -> None:
    print(digest("typethon"), digest(""))
    print(sign(b"key", "message"))
    print(b64decode(sign(b"key", "message")).hex())
    print(compare_digest(digest("a"), digest("a")), compare_digest(digest("a"), digest("b")))
    print(len(token_hex(4)))


if __name__ == "__main__":
    main()
