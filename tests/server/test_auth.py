import importlib.util
from pathlib import Path

import pytest
from support.native import GUARD, run_cpython, run_native

BCRYPT = """import bcrypt


def main() -> None:
    print(bcrypt.hashpw(b"U*U", b"$2a$05$CCCCCCCCCCCCCCCCCCCCC.").decode("ascii"))
    print(bcrypt.hashpw(b"U*U*", b"$2a$05$CCCCCCCCCCCCCCCCCCCCC.").decode("ascii"))
    print(bcrypt.hashpw(b"U*U*U", b"$2a$05$XXXXXXXXXXXXXXXXXXXXXO").decode("ascii"))
    print(bcrypt.hashpw(b"", b"$2a$05$CCCCCCCCCCCCCCCCCCCCC.").decode("ascii"))
    long = b"0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
    print(bcrypt.hashpw(long, b"$2a$05$abcdefghijklmnopqrstuu").decode("ascii"))
    print(bcrypt.checkpw(b"U*U", b"$2a$05$CCCCCCCCCCCCCCCCCCCCC.E5YPO9kmyuRGyh0XouQYb4YMJKvyOeW"))
    print(bcrypt.checkpw(b"U*u", b"$2a$05$CCCCCCCCCCCCCCCCCCCCC.E5YPO9kmyuRGyh0XouQYb4YMJKvyOeW"))
    salt = bcrypt.gensalt(rounds=4)
    print(len(salt), salt.decode("ascii")[:7])
    hashed = bcrypt.hashpw(b"secret", salt)
    print(len(hashed), hashed.decode("ascii")[:7], bcrypt.checkpw(b"secret", hashed), bcrypt.checkpw(b"Secret", hashed))
    try:
        bcrypt.hashpw(b"secret", b"not a salt")
    except ValueError as error:
        print(error)
"""
BCRYPT_OUT = """$2a$05$CCCCCCCCCCCCCCCCCCCCC.E5YPO9kmyuRGyh0XouQYb4YMJKvyOeW
$2a$05$CCCCCCCCCCCCCCCCCCCCC.VGOzA784oUp/Z0DY336zx7pLYAy0lwK
$2a$05$XXXXXXXXXXXXXXXXXXXXXOAcXxm9kjPGEMsLznoKqmqw7tc8WCx4a
$2a$05$CCCCCCCCCCCCCCCCCCCCC.7uG0VCzI2bS7j6ymqJi9CdcdxiRTWNy
$2a$05$abcdefghijklmnopqrstuu5s2v8.iXieOjg/.AySBTTZIIVFJeBui
True
False
29 $2b$04$
60 $2b$04$ True False
Invalid salt
"""

ARGON2 = """from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher
from pwdlib.hashers.bcrypt import BcryptHasher

I1 = "$argon2i$v=19$m=65536,t=2,p=1$c29tZXNhbHQ$wWKIMhR9lyDFvRz9YTZweHKfbftvj+qf+YFY4NeBbtA"
ID1 = "$argon2id$v=19$m=65536,t=2,p=1$c29tZXNhbHQ$CTFhFdXPJO1aFaMaO6Mm5c8y7cJHAph8ArZWb2GRPPc"
I4 = "$argon2i$v=19$m=65536,t=2,p=4$c29tZXNhbHQ$RdescudvJCsgt3ub+b+dWRWJTmaaJObG"
B1 = "$2a$05$CCCCCCCCCCCCCCCCCCCCC.E5YPO9kmyuRGyh0XouQYb4YMJKvyOeW"


def main() -> None:
    hashers = PasswordHash((Argon2Hasher(time_cost=1, memory_cost=64, parallelism=2), BcryptHasher(rounds=4)))
    print(hashers.verify("password", I1), hashers.verify("passwore", I1))
    print(hashers.verify("password", ID1), hashers.verify("passwore", ID1))
    print(hashers.verify("password", I4), hashers.verify("passwore", I4))
    print(hashers.verify("U*U", B1), hashers.verify("U*u", B1))
    made = hashers.hash("pw")
    print(made.startswith("$argon2id$v=19$m=64,t=1,p=2$"), len(made))
    print(hashers.verify("pw", made), hashers.verify("pW", made))
    ok, updated = hashers.verify_and_update("U*U", B1)
    print(ok, updated is not None and updated.startswith("$argon2id$"))
    print(PasswordHash.recommended().hash("x").startswith("$argon2id$v=19$m=65536,t=3,p=4$"))
"""
ARGON2_OUT = """True False
True False
True False
True False
True 94
True False
True True
True
"""

PASSLIB = """from passlib.context import CryptContext

context = CryptContext(schemes=["bcrypt"], deprecated="auto", bcrypt__rounds=4)


def main() -> None:
    hashed = context.hash("secret")
    print(hashed.startswith("$2b$04$"), len(hashed))
    print(context.verify("secret", hashed), context.verify("Secret", hashed))
    print(context.verify("U*U", "$2a$05$CCCCCCCCCCCCCCCCCCCCC.E5YPO9kmyuRGyh0XouQYb4YMJKvyOeW"))
    print(context.identify(hashed), context.needs_update(hashed))
    try:
        context.verify("secret", "plain")
    except ValueError:
        print("unknown hash")
"""
PASSLIB_OUT = """True 60
True False
True
bcrypt False
unknown hash
"""

JWT = """from datetime import datetime, timezone
from typing import Any

import jwt
from jwt.exceptions import ExpiredSignatureError, InvalidSignatureError, InvalidTokenError

KEY = "secret"
ALGORITHM = "HS256"


def attempt(token: str, key: str, algorithm: str) -> str:
    try:
        return "ok " + str(jwt.decode(token, key, algorithms=[algorithm]).get("sub"))
    except ExpiredSignatureError as error:
        return "expired: " + str(error)
    except InvalidSignatureError as error:
        return "signature: " + str(error)
    except InvalidTokenError as error:
        return "invalid: " + str(error)


def main() -> None:
    first: dict[str, Any] = {"sub": "1234567890", "name": "John Doe", "iat": 1516239022}
    print(jwt.encode(first, "your-256-bit-secret", algorithm="HS256"))
    second: dict[str, Any] = {"sub": "ann", "exp": datetime(2100, 1, 1, tzinfo=timezone.utc)}
    token = jwt.encode(second, KEY, algorithm=ALGORITHM)
    print(token)
    third: dict[str, Any] = {"sub": "ann", "exp": 1}
    old = jwt.encode(third, KEY, algorithm=ALGORITHM)
    print(old)
    print(attempt(token, KEY, "HS256"))
    print(attempt(token, "other", "HS256"))
    print(attempt(token, KEY, "HS512"))
    print(attempt(old, KEY, "HS256"))
    print(attempt("abc", KEY, "HS256"))
    print(jwt.encode({"sub": "ann"}, KEY, algorithm="HS512", headers={"kid": "k1"}))
    print(jwt.encode({"sub": "\\u00e9", "ok": True, "n": None, "list": [1, 2.5]}, KEY, algorithm="HS384"))
    claimed = jwt.encode({"sub": "ann", "aud": "web", "iss": "me"}, KEY, algorithm=ALGORITHM)
    print(claimed)
    print(attempt(claimed, KEY, "HS256"))
    print(jwt.decode(claimed, KEY, algorithms=["HS256"], audience="web", issuer="me").get("sub"))
"""
JWT_OUT = """\
eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIiwibmFtZSI6IkpvaG4gRG9lIiwiaWF0IjoxNTE2MjM5MDIyfQ.SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c
eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJhbm4iLCJleHAiOjQxMDI0NDQ4MDB9.cVrBox_0L5FHo58JlSpt6Ps2mCR4bbdeBriZf7WfYKk
eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJhbm4iLCJleHAiOjF9.o_xmX6GZZUUwV_cSlKNTuX0sr5TcZ8jJ3A0zi4zjbt0
ok ann
signature: Signature verification failed
invalid: The specified alg value is not allowed
expired: Signature has expired
invalid: Not enough segments
eyJhbGciOiJIUzUxMiIsImtpZCI6ImsxIiwidHlwIjoiSldUIn0.eyJzdWIiOiJhbm4ifQ.uJxKCJgrw_9mLAWKXtevBLSifs6zNtY8pcuMQxGyvMEy41847m5yJjjKWxqAR1EdIGbnmKxdHYorS0gsuwoa_A
eyJhbGciOiJIUzM4NCIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJcdTAwZTkiLCJvayI6dHJ1ZSwibiI6bnVsbCwibGlzdCI6WzEsMi41XX0.oQfXm9gymuCiaV3YNmYDjm-mcjcNi26MxLRlzPgOiXp9zWZYPflY8e6s8ara349K
eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJhbm4iLCJhdWQiOiJ3ZWIiLCJpc3MiOiJtZSJ9.z42q8lKT7rqUHitEOaN2m7V7l-Qri6NkABcOoY_6L2I
invalid: Invalid audience
ann
"""

JOSE = """from typing import Any

from jose import JWTError, jwt


def main() -> None:
    claims: dict[str, Any] = {"sub": "1234567890", "name": "John Doe", "iat": 1516239022}
    token = jwt.encode(claims, "your-256-bit-secret", algorithm="HS256")
    print(token)
    print(jwt.decode(token, "your-256-bit-secret", algorithms=["HS256"]).get("name"))
    try:
        jwt.decode(token, "other", algorithms=["HS256"])
    except JWTError as error:
        print(error)
"""
JOSE_OUT = """\
eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIiwibmFtZSI6IkpvaG4gRG9lIiwiaWF0IjoxNTE2MjM5MDIyfQ.SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c
John Doe
Signature verification failed.
"""

CASES = {
    "bcrypt": (BCRYPT, BCRYPT_OUT, "bcrypt"),
    "argon2": (ARGON2, ARGON2_OUT, "pwdlib"),
    "passlib": (PASSLIB, PASSLIB_OUT, "passlib"),
    "jwt": (JWT, JWT_OUT, "jwt"),
    "jose": (JOSE, JOSE_OUT, "jose"),
}


@pytest.mark.parametrize("name", CASES)
def test_the_published_vectors_come_out_as_written(name: str, tmp_path: Path) -> None:
    program, expected, _ = CASES[name]
    got = run_native(program + GUARD, tmp_path, name)
    assert (got.returncode, got.stderr) == (0, "")
    assert got.stdout == expected


@pytest.mark.parametrize("name", [n for n, (_, _, module) in CASES.items() if importlib.util.find_spec(module)])
def test_the_library_prints_the_same_where_it_is_installed(name: str, tmp_path: Path) -> None:
    program, expected, _ = CASES[name]
    want = run_cpython(program + GUARD)
    assert want.returncode == 0, want.stderr
    got = run_native(program + GUARD, tmp_path, name)
    assert got.stdout == want.stdout == expected
