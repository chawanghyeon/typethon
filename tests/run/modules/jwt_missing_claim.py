from typing import Any

import jwt
from jwt.exceptions import InvalidTokenError, MissingRequiredClaimError

KEY = "a-secret-key-that-is-long-enough-for-hs256"


def main() -> None:
    claims: dict[str, Any] = {"sub": "ann"}
    token = jwt.encode(claims, KEY, algorithm="HS256")
    try:
        jwt.decode(token, KEY, algorithms=["HS256"], options={"require": ["exp"]})
    except MissingRequiredClaimError as e:
        print(e, repr(e), e.args, e.claim)
    try:
        jwt.decode(token, KEY, algorithms=["HS256"], audience="shop")
    except InvalidTokenError as e:
        print(e, repr(e))
    try:
        jwt.decode(token, KEY, algorithms=["HS256"], issuer="shop")
    except InvalidTokenError as e:
        print(e, repr(e))


if __name__ == "__main__":
    main()
