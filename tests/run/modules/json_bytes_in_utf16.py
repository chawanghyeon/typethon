import base64
import hashlib
import hmac
import json

import jwt

KEY = "0123456789abcdef0123456789abcdef"


def part(raw: bytes) -> bytes:
    return base64.urlsafe_b64encode(raw).rstrip(b"=")


def signed(header: bytes, payload: bytes) -> str:
    body = part(header) + b"." + part(payload)
    return (body + b"." + part(hmac.new(KEY.encode(), body, hashlib.sha256).digest())).decode()


def decoded(name: str, header: bytes, payload: bytes) -> None:
    try:
        print(name, jwt.decode(signed(header, payload), KEY, algorithms=["HS256"]))
    except jwt.InvalidTokenError as e:
        print(name, type(e).__name__)


def loaded(raw: bytes) -> None:
    try:
        print(raw, json.loads(raw))
    except ValueError as e:
        print(raw, type(e).__name__)


def main() -> None:
    header = '{"alg": "HS256", "typ": "JWT"}'
    text = '{"sub": "café"}'
    plain = text.encode()
    decoded("utf-8", header.encode(), plain)
    decoded("utf-8-sig", header.encode("utf-8-sig"), text.encode("utf-8-sig"))
    decoded("utf-16", header.encode("utf-16"), text.encode("utf-16"))
    decoded("utf-16-le", header.encode("utf-16-le"), text.encode("utf-16-le"))
    decoded("utf-16-be", header.encode("utf-16-be"), text.encode("utf-16-be"))
    decoded("latin-1", header.encode(), text.encode("latin-1"))
    for value in ("7", "[]", '"é"', '{"a": [1, "𝄞"]}'):
        loaded(value.encode("utf-16"))
        loaded(value.encode("utf-16-le"))
        loaded(value.encode("utf-16-be"))
    for raw in (b"", b"\0", b"\0\0", b"1\0\0", b"\xff\xfe", b"\xfe\xff\0"):
        loaded(raw)


if __name__ == "__main__":
    main()
