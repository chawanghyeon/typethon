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

JWT_KEYS = """import jwt
from jwt.exceptions import InvalidKeyError

PEM = "-----BEGIN PUBLIC KEY-----\\nMFkw\\n-----END PUBLIC KEY-----\\n"
OPEN = "-----BEGIN PUBLIC KEY-----\\nMFkw\\n"


def signed(key: str) -> str:
    try:
        return str(jwt.encode({"sub": "a"}, key, algorithm="HS256").count("."))
    except InvalidKeyError as error:
        return str(error)


def checked(key: str) -> str:
    token = jwt.encode({"sub": "a"}, "secret", algorithm="HS256")
    try:
        return str(jwt.decode(token, key, algorithms=["HS256"]).get("sub"))
    except InvalidKeyError as error:
        return str(error)


def main() -> None:
    keys = ["secret", "", PEM, OPEN, "ssh-rsa AAAA a@b", "key ssh-rsa"]
    keys += ['{"kty": "oct", "k": "c2VjcmV0"}', '[{"a": {"kty": 1}}]', '{"a": 1}', "5"]
    for key in keys:
        print(signed(key))
    print(checked("secret"))
    print(checked(""))
    print(checked(PEM))
"""
ASYMMETRIC = "The specified key is an asymmetric key or x509 certificate and should not be used as an HMAC secret.\n"
AS_JWK = (
    "The specified key looks like a JWK and should not be used directly as an HMAC secret. "
    "Load it via PyJWK / HMACAlgorithm.from_jwk first.\n"
)
EMPTY = "HMAC key must not be empty.\n"
JWT_KEYS_OUT = f"2\n{EMPTY}{ASYMMETRIC}2\n{ASYMMETRIC}2\n{AS_JWK}{AS_JWK}2\n2\na\n{EMPTY}{ASYMMETRIC}"

JWT_TOKENS = """import json
from typing import Any

import jwt
from jwt.exceptions import InvalidTokenError

KEY = "secret"
LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"


def attempt(token: str) -> str:
    try:
        return "ok " + str(jwt.decode(token, KEY, algorithms=["HS256", "HS512"]).get("sub"))
    except InvalidTokenError as error:
        return type(error).__name__ + ": " + str(error)


def headed(headers: dict[str, Any]) -> str:
    try:
        return attempt(jwt.encode({"sub": "a"}, KEY, algorithm="HS256", headers=headers))
    except InvalidTokenError as error:
        return "encode " + type(error).__name__ + ": " + str(error)


def main() -> None:
    token = jwt.encode({"sub": "a"}, KEY, algorithm="HS256")
    for tail in ["", "=", "==", "=!", "!"]:
        print(attempt(token + tail))
    print(attempt(token[:-1] + LETTERS[LETTERS.find(token[-1]) + 1]))
    print(attempt("=.x.y"))
    print(headed({"alg": "HS512"}))
    print(headed({"crit": ["exp2"]}))
    print(headed({"crit": []}))
    print(headed({"crit": [1]}))
    print(headed({"crit": ["b64"]}))
    print(headed({"kid": 5}))
    texts = ['{"exp": null}', '{"exp": [1]}', '{"exp": "x"}']
    texts += ['{"nbf": {}}', '{"iat": null}', '{"sub": 5}', '{"jti": 5}']
    for text in texts:
        claims: dict[str, Any] = json.loads(text)
        print(attempt(jwt.encode(claims, KEY, algorithm="HS256")))
"""
JWT_TOKENS_OUT = """ok a
ok a
DecodeError: Invalid crypto padding
DecodeError: Invalid crypto padding
DecodeError: Invalid crypto padding
DecodeError: Invalid crypto padding
DecodeError: Invalid header padding
ok a
InvalidTokenError: Unsupported critical extension: exp2
InvalidTokenError: Invalid 'crit' header: must be a non-empty list
InvalidTokenError: Invalid 'crit' header: values must be strings
InvalidTokenError: Critical extension 'b64' is missing from headers
encode InvalidTokenError: Key ID header parameter must be a string
DecodeError: Expiration Time claim (exp) must be an integer.
DecodeError: Expiration Time claim (exp) must be an integer.
DecodeError: Expiration Time claim (exp) must be an integer.
DecodeError: Not Before claim (nbf) must be an integer.
InvalidIssuedAtError: Issued At claim (iat) must be an integer.
InvalidSubjectError: Subject must be a string
InvalidJTIError: JWT ID must be a string
"""

JWT_OPTIONS = """import jwt
from jwt.exceptions import InvalidAudienceError, InvalidKeyError

KEY = "secret"


def strict(token: str) -> str:
    try:
        return str(jwt.decode(token, KEY, algorithms=["HS256"], audience="me", options={"strict_aud": True}).get("sub"))
    except InvalidAudienceError as error:
        return str(error)


def main() -> None:
    print(strict(jwt.encode({"sub": "a", "aud": "me"}, KEY, algorithm="HS256")))
    print(strict(jwt.encode({"sub": "a", "aud": "you"}, KEY, algorithm="HS256")))
    several = jwt.encode({"sub": "a", "aud": ["me", "other"]}, KEY, algorithm="HS256")
    print(strict(several))
    print(jwt.decode(several, KEY, algorithms=["HS256"], audience="me").get("sub"))
    try:
        jwt.decode(several, KEY, algorithms=["HS256"], options={"enforce_minimum_key_length": True})
    except InvalidKeyError as error:
        print(error)
    old = jwt.encode({"sub": "a", "exp": 1000}, KEY, algorithm="HS256")
    print(jwt.decode(old, options={"verify_signature": False}).get("sub"))
"""
JWT_OPTIONS_OUT = """a
Audience doesn't match (strict)
Invalid claim format in token (strict)
a
The HMAC key is 6 bytes long, which is below the minimum recommended length \
of 32 bytes for SHA256. See RFC 7518 Section 3.2.
a
"""

JOSE_CLAIMS = """import json
from typing import Any

from jose import JWTError, jwt
from jose.exceptions import JOSEError

KEY = "secret"
PEM = "-----BEGIN PUBLIC KEY-----\\nMFkw\\n-----END PUBLIC KEY-----\\n"


def read(token: str, options: dict[str, Any]) -> str:
    try:
        return "ok " + str(jwt.decode(token, KEY, algorithms=["HS256"], options=options).get("sub"))
    except JWTError as error:
        return type(error).__name__ + ": " + str(error)


def handed(token: str, access: str) -> str:
    try:
        return "ok " + str(jwt.decode(token, KEY, algorithms=["HS256"], access_token=access).get("sub"))
    except JWTError as error:
        return type(error).__name__ + ": " + str(error)


def main() -> None:
    token = jwt.encode({"sub": "a"}, KEY, algorithm="HS256")
    old = jwt.encode({"sub": "a", "exp": 1000}, KEY, algorithm="HS256")
    print(read(token, {"require_exp": True}))
    print(read(token, {"require_sub": True}))
    print(read(token, {"require_team": True}))
    print(read(old, {"verify_signature": False}))
    print(read(old, {"verify_exp": False}))
    print(read(old, {"verify_exp": False, "require_exp": True}))
    print(jwt.decode(token, KEY, algorithms=["HS256"], audience="x").get("sub"))
    print(jwt.decode(token + "=!", KEY, algorithms=["HS256"]).get("sub"))
    texts = ['{"sub": "a", "iat": 4102444800}', '{"nbf": 4102444800}', '{"aud": []}', '{"exp": "x"}', '{"sub": 5}']
    for text in texts:
        claims: dict[str, Any] = json.loads(text)
        print(read(jwt.encode(claims, KEY, algorithm="HS256"), {"verify_signature": True}))
    hashed = jwt.encode({"sub": "a", "at_hash": "ungWv48Bz-pBQUDeXa4iIw"}, KEY, algorithm="HS256")
    print(read(hashed, {"verify_signature": True}))
    print(handed(hashed, "abc"))
    print(handed(hashed, "abd"))
    try:
        jwt.encode({"sub": "a"}, PEM, algorithm="HS256")
    except JOSEError as error:
        print(type(error).__name__, error)
    try:
        jwt.decode(token, PEM, algorithms=["HS256"])
    except JOSEError as error:
        print(type(error).__name__, error)
"""
JOSE_CLAIMS_OUT = f"""JWTError: missing required key "exp" among claims
ok a
JWTError: missing required key "team" among claims
ExpiredSignatureError: Signature has expired.
ok a
ExpiredSignatureError: Signature has expired.
a
a
ok a
JWTClaimsError: The token is not yet valid (nbf)
JWTClaimsError: Invalid audience
JWTClaimsError: Expiration Time claim (exp) must be an integer.
JWTClaimsError: Subject must be a string.
JWTClaimsError: No access_token provided to compare against at_hash claim.
ok a
JWTClaimsError: at_hash claim does not match access_token.
JWSError {ASYMMETRIC}JWKError {ASYMMETRIC}"""

PWDLIB = """from pwdlib import PasswordHash
from pwdlib.exceptions import HashGenerationError, HashVerificationError, UnknownHashError
from pwdlib.hashers.argon2 import Argon2Hasher
from pwdlib.hashers.bcrypt import BcryptHasher

SHORT = "$argon2id$v=19$m=64,t=1,p=1$c29tZXNhbHQ"


def main() -> None:
    first = PasswordHash((BcryptHasher(rounds=4), Argon2Hasher(time_cost=1, memory_cost=64, parallelism=1)))
    try:
        first.hash("a" * 73)
    except HashGenerationError as error:
        print(error)
    hashed = first.hash("a" * 72)
    print(first.verify("a" * 72, hashed), first.verify("a" * 71, hashed))
    try:
        first.verify("a" * 73, hashed)
    except HashVerificationError as error:
        print(error)
    for text in ["$argon2id$junk", "$2b$04$short", "plain", ""]:
        try:
            print(first.verify("pw", text))
        except UnknownHashError as error:
            print(error)
    try:
        first.verify("pw", SHORT)
    except HashVerificationError as error:
        print(error)
    weak = PasswordHash((Argon2Hasher(time_cost=1, memory_cost=64, parallelism=1), BcryptHasher(rounds=4)))
    strong = PasswordHash((Argon2Hasher(time_cost=1, memory_cost=64, parallelism=2), BcryptHasher(rounds=4)))
    for made in [weak.hash("pw"), strong.hash("pw")]:
        ok, updated = strong.verify_and_update("pw", made)
        print(ok, updated is not None and strong.verify("pw", updated))
        print(strong.verify_and_update("no", made))
    raised = PasswordHash((BcryptHasher(rounds=5), Argon2Hasher(time_cost=1, memory_cost=64, parallelism=1)))
    ok, renewed = raised.verify_and_update("a" * 72, hashed)
    print(ok, renewed is not None and renewed.startswith("$2b$05$"))
"""
UNKNOWN_HASH = "This hash can't be identified. Make sure it's valid and that its corresponding hasher is enabled.\n"
PWDLIB_OUT = f"""Password hash generation failed.
True False
Password verification failed.
{UNKNOWN_HASH * 4}Password verification failed.
True True
(False, None)
True False
(False, None)
True True
"""

PASSLIB_ROUNDS = """from passlib.context import CryptContext


def main() -> None:
    low = CryptContext(schemes=["bcrypt"], deprecated="auto", bcrypt__rounds=4)
    high = CryptContext(schemes=["bcrypt"], deprecated="auto", bcrypt__rounds=5)
    plain = CryptContext(schemes=["bcrypt"], deprecated="auto")
    hashed = low.hash("secret")
    print(low.needs_update(hashed), high.needs_update(hashed), plain.needs_update(hashed))
    ok, updated = high.verify_and_update("secret", hashed)
    print(ok, updated is not None and updated.startswith("$2b$05$"))
    print(low.verify_and_update("secret", hashed), high.verify_and_update("Secret", hashed))
"""
PASSLIB_ROUNDS_OUT = """False True False
True True
(True, None) (False, None)
"""

CASES = {
    "bcrypt": (BCRYPT, BCRYPT_OUT, "bcrypt"),
    "argon2": (ARGON2, ARGON2_OUT, "pwdlib"),
    "passlib": (PASSLIB, PASSLIB_OUT, "passlib"),
    "jwt": (JWT, JWT_OUT, "jwt"),
    "jose": (JOSE, JOSE_OUT, "jose"),
    "jwt_keys": (JWT_KEYS, JWT_KEYS_OUT, "jwt"),
    "jwt_tokens": (JWT_TOKENS, JWT_TOKENS_OUT, "jwt"),
    "jwt_options": (JWT_OPTIONS, JWT_OPTIONS_OUT, "jwt"),
    "jose_claims": (JOSE_CLAIMS, JOSE_CLAIMS_OUT, "jose"),
    "pwdlib": (PWDLIB, PWDLIB_OUT, "pwdlib"),
    "passlib_rounds": (PASSLIB_ROUNDS, PASSLIB_ROUNDS_OUT, "passlib"),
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
