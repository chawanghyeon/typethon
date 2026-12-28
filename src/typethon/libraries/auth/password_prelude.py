from typethon.middle.limits import AS_INT
from typethon.middle.natives import Library, Native, Natives, native
from typethon.middle.types import BYTES, INT

BCRYPT_HEADER, ARGON2_HEADER = "crypto/bcrypt.h", "crypto/argon2.h"
COSTS = (*(BYTES,) * 4, *(INT,) * 4, AS_INT, AS_INT)
NATIVES: Natives = {
    "bcrypt_hash": (Native((BYTES, BYTES), BYTES, "tt_bcrypt_hash", (BCRYPT_HEADER,)),),
    "bcrypt_salt": (Native((BYTES, INT, BYTES), BYTES, "tt_bcrypt_salt", (BCRYPT_HEADER,)),),
    "argon2": (native(COSTS, BYTES, "tt_argon2_hash", (ARGON2_HEADER,)),),
}

TOO_LONG = "password cannot be longer than 72 bytes, truncate manually if necessary (e.g. my_password[:72])"
LIBRARIES = {
    "bcrypt": Library(
        {"hashpw": "_bcrypt_hashpw", "gensalt": "_bcrypt_gensalt", "checkpw": "_bcrypt_checkpw"},
        {},
        ("bcrypt_core", "bcrypt"),
    ),
    "pwdlib": Library(
        {"PasswordHash": "PasswordHash"},
        {"hashers": "pwdlib.hashers", "exceptions": "pwdlib.exceptions"},
        ("bcrypt_core", "argon_core", "pwdlib"),
    ),
    "pwdlib.exceptions": Library(
        {name: name for name in ("PwdlibError", "UnknownHashError", "HashGenerationError", "HashVerificationError")},
        {},
        ("bcrypt_core", "argon_core", "pwdlib"),
    ),
    "pwdlib.hashers": Library(
        {},
        {"argon2": "pwdlib.hashers.argon2", "bcrypt": "pwdlib.hashers.bcrypt"},
        ("bcrypt_core", "argon_core", "pwdlib"),
    ),
    "pwdlib.hashers.argon2": Library({"Argon2Hasher": "Argon2Hasher"}, {}, ("bcrypt_core", "argon_core", "pwdlib")),
    "pwdlib.hashers.bcrypt": Library({"BcryptHasher": "BcryptHasher"}, {}, ("bcrypt_core", "argon_core", "pwdlib")),
    "passlib": Library({}, {"context": "passlib.context"}, ("bcrypt_core", "passlib")),
    "passlib.context": Library({"CryptContext": "CryptContext"}, {}, ("bcrypt_core", "passlib")),
}
SHOWN = {
    "_bcrypt_hashpw": "bcrypt.hashpw",
    "_bcrypt_gensalt": "bcrypt.gensalt",
    "_bcrypt_checkpw": "bcrypt.checkpw",
}
HASHERS = {"Argon2Hasher": "argon2", "BcryptHasher": "bcrypt"}
SCHEMES = ("bcrypt",)

BCRYPT_CORE = f"""
def ttw__bcrypt_run(password: bytes, setting: bytes) -> bytes:
    if len(password) > 72:
        raise ValueError("{TOO_LONG}")
    return ttw__native_bcrypt_hash(password, setting)


def ttw__bcrypt_make(password: bytes, rounds: int, prefix: bytes) -> str:
    raw: bytes = ttw__native_random_bytes(16)
    setting: bytes = ttw__native_bcrypt_salt(raw, rounds, prefix)
    return ttw__bcrypt_run(password, setting).decode("ascii")


def ttw__bcrypt_check(password: bytes, hashed: str) -> bool:
    expected: bytes = hashed.encode("utf-8")
    return ttw__native_equal(ttw__bcrypt_run(password, expected), expected)


def ttw__bcrypt_known(hashed: str) -> bool:
    return hashed.startswith("$2a$") or hashed.startswith("$2b$") or hashed.startswith("$2y$")
"""

BCRYPT = """
def _bcrypt_gensalt(rounds: int = 12, prefix: bytes = b"2b") -> bytes:
    raw: bytes = ttw__native_random_bytes(16)
    return ttw__native_bcrypt_salt(raw, rounds, prefix)


def _bcrypt_hashpw(password: bytes, salt: bytes) -> bytes:
    return ttw__bcrypt_run(password, salt)


def _bcrypt_checkpw(password: bytes, hashed_password: bytes) -> bool:
    return ttw__native_equal(_bcrypt_hashpw(password, hashed_password), hashed_password)
"""

ARGON_CORE = """
def ttw__argon_kind(name: str) -> int:
    if name == "argon2d":
        return 0
    if name == "argon2i":
        return 1
    if name == "argon2id":
        return 2
    return -1


def ttw__argon_b64(raw: bytes) -> str:
    encoded: bytes = ttw__native_b64_encode(raw, b"+/")
    return encoded.rstrip(b"=").decode("ascii")


def ttw__argon_unb64(text: str) -> tuple[bool, bytes]:
    padded = text + "=" * ((4 - len(text) % 4) % 4)
    try:
        raw: bytes = ttw__native_b64_decode(padded, b"+/", True)
        return (ttw__argon_b64(raw) == text, raw)
    except ValueError:
        return (False, b"")


def ttw__argon_make(password: bytes, name: str, time: int, memory: int, lanes: int) -> str:
    salt: bytes = ttw__native_random_bytes(16)
    tag: bytes = ttw__native_argon2(password, salt, b"", b"", time, memory, lanes, 32, ttw__argon_kind(name), 19)
    return f"${name}$v=19$m={memory},t={time},p={lanes}${ttw__argon_b64(salt)}${ttw__argon_b64(tag)}"


def ttw__argon_number(text: str) -> tuple[bool, int]:
    if text == "" or len(text) > 10 or not text.isascii() or not text.isdigit():
        return (False, 0)
    return (True, int(text))


def ttw__argon_field(text: str, name: str) -> tuple[bool, int]:
    if not text.startswith(name + "="):
        return (False, 0)
    return ttw__argon_number(text[len(name) + 1 :])


def ttw__argon_version(parts: list[str]) -> tuple[bool, int]:
    if len(parts) > 2 and parts[2].startswith("v="):
        found, version = ttw__argon_field(parts[2], "v")
        return (found and len(parts) > 3, version)
    return (len(parts) > 2, 16)


def ttw__argon_settings(encoded: str) -> tuple[bool, list[int], list[str]]:
    parts = encoded.split("$")
    found, version = ttw__argon_version(parts)
    if not found or parts[0] != "" or ttw__argon_kind(parts[1]) < 0:
        return (False, [], [])
    at = 3 if parts[2].startswith("v=") else 2
    settings = parts[at].split(",")
    if len(settings) != 3:
        return (False, [], [])
    ok_m, memory = ttw__argon_field(settings[0], "m")
    ok_t, time = ttw__argon_field(settings[1], "t")
    ok_p, lanes = ttw__argon_field(settings[2], "p")
    return (ok_m and ok_t and ok_p, [ttw__argon_kind(parts[1]), version, time, memory, lanes], parts[at + 1 :])


def ttw__argon_known(encoded: str) -> bool:
    ok, settings, rest = ttw__argon_settings(encoded)
    if not ok or len(rest) == 0:
        return ok
    digest = "$".join(rest[1:])
    return rest[0] != "" and (len(rest) == 1 or (digest != "" and "\\n" not in digest))


def ttw__argon_exact(encoded: str, settings: list[int]) -> bool:
    costs = f"$m={settings[3]},t={settings[2]},p={settings[4]}$"
    return costs in encoded and ("$v=" not in encoded or f"$v={settings[1]}$" in encoded)


def ttw__argon_check(password: bytes, encoded: str) -> bool:
    ok, settings, rest = ttw__argon_settings(encoded)
    if not ok or len(rest) != 2 or not ttw__argon_exact(encoded, settings):
        raise ValueError("Decoding failed")
    ok_s, salt = ttw__argon_unb64(rest[0])
    ok_h, expected = ttw__argon_unb64(rest[1])
    if not (ok_s and ok_h):
        raise ValueError("Decoding failed")
    tag: bytes = ttw__native_argon2(
        password, salt, b"", b"", settings[2], settings[3], settings[4], len(expected), settings[0], settings[1]
    )
    return ttw__native_equal(tag, expected)
"""

PWDLIB = """
class PwdlibError(Exception):
    pass


class UnknownHashError(PwdlibError):
    pass


class HashGenerationError(PwdlibError):
    pass


class HashVerificationError(PwdlibError):
    pass


class Argon2Hasher:
    def __init__(self, time_cost: int = 3, memory_cost: int = 65536, parallelism: int = 4) -> None:
        self.ttw__time_cost: int = time_cost
        self.ttw__memory_cost: int = memory_cost
        self.ttw__parallelism: int = parallelism

    def hash(self, password: str) -> str:
        try:
            return ttw__argon_make(
                password.encode("utf-8"), "argon2id", self.ttw__time_cost, self.ttw__memory_cost, self.ttw__parallelism
            )
        except ValueError:
            raise HashGenerationError("Password hash generation failed.")

    def verify(self, password: str, hash: str) -> bool:
        try:
            return ttw__argon_check(password.encode("utf-8"), hash)
        except ValueError:
            raise HashVerificationError("Password verification failed.")

    def identify(self, hash: str) -> bool:
        return ttw__argon_known(hash)

    def check_needs_rehash(self, hash: str) -> bool:
        ok, settings, rest = ttw__argon_settings(hash)
        if not ok or len(rest) != 2 or len(rest[0]) != 22 or len(rest[1]) != 43:
            return True
        return settings != [2, 19, self.ttw__time_cost, self.ttw__memory_cost, self.ttw__parallelism]


class BcryptHasher:
    def __init__(self, rounds: int = 12) -> None:
        self.rounds: int = rounds

    def hash(self, password: str) -> str:
        try:
            return ttw__bcrypt_make(password.encode("utf-8"), self.rounds, b"2b")
        except ValueError:
            raise HashGenerationError("Password hash generation failed.")

    def verify(self, password: str, hash: str) -> bool:
        try:
            return ttw__bcrypt_check(password.encode("utf-8"), hash)
        except ValueError:
            raise HashVerificationError("Password verification failed.")

    def identify(self, hash: str) -> bool:
        if not (ttw__bcrypt_known(hash) or hash.startswith("$2x$")):
            return False
        if len(hash.removesuffix("\\n")) != 60 or hash[6:7] != "$":
            return False
        if not (hash[4:6].isascii() and hash[4:6].isdigit()):
            return False
        for letter in hash[7:60]:
            if not letter.isascii() or not (letter.isalnum() or letter in "+/."):
                return False
        return True

    def check_needs_rehash(self, hash: str) -> bool:
        return hash[:7] != f"$2b${self.rounds:02d}$"


class PasswordHash:
    def __init__(
        self,
        *,
        ttw__first: str,
        ttw__second: str,
        ttw__argon: own[Argon2Hasher],
        ttw__bcrypt: own[BcryptHasher],
    ) -> None:
        self.ttw__first: str = ttw__first
        self.ttw__second: str = ttw__second
        self.ttw__argon: Argon2Hasher = ttw__argon
        self.ttw__bcrypt_hasher: BcryptHasher = ttw__bcrypt

    @staticmethod
    def recommended() -> "PasswordHash":
        return PasswordHash(ttw__first="argon2", ttw__second="", ttw__argon=Argon2Hasher(), ttw__bcrypt=BcryptHasher())

    def ttw__claims(self, name: str, hash: str) -> bool:
        if name == "argon2":
            return self.ttw__argon.identify(hash)
        if name == "bcrypt":
            return self.ttw__bcrypt_hasher.identify(hash)
        return False

    def ttw__scheme(self, hash: str) -> str:
        if self.ttw__claims(self.ttw__first, hash):
            return self.ttw__first
        if self.ttw__claims(self.ttw__second, hash):
            return self.ttw__second
        raise UnknownHashError(
            "This hash can't be identified. "
            "Make sure it's valid and that its corresponding hasher is enabled."
        )

    def hash(self, password: str) -> str:
        if self.ttw__first == "bcrypt":
            return self.ttw__bcrypt_hasher.hash(password)
        return self.ttw__argon.hash(password)

    def verify(self, password: str, hash: str) -> bool:
        if self.ttw__scheme(hash) == "argon2":
            return self.ttw__argon.verify(password, hash)
        return self.ttw__bcrypt_hasher.verify(password, hash)

    def verify_and_update(self, password: str, hash: str) -> tuple[bool, str | None]:
        found = self.ttw__scheme(hash)
        if not self.verify(password, hash):
            return (False, None)
        stale = self.ttw__bcrypt_hasher.check_needs_rehash(hash)
        if found == "argon2":
            stale = self.ttw__argon.check_needs_rehash(hash)
        if found != self.ttw__first or stale:
            return (True, self.hash(password))
        return (True, None)
"""

PASSLIB = """
class CryptContext:
    def __init__(self, schemes: list[str], deprecated: str = "auto", bcrypt__rounds: int | None = None) -> None:
        if len(schemes) == 0:
            raise ValueError("at least one scheme must be specified")
        for scheme in schemes:
            if scheme != "bcrypt":
                raise ValueError(f"unsupported scheme '{scheme}': typethon hashes with bcrypt only")
        self.ttw__rounds: int = 12
        self.ttw__fixed: bool = False
        if bcrypt__rounds is not None:
            self.ttw__rounds = bcrypt__rounds
            self.ttw__fixed = True

    def ttw__check_secret(self, secret: str) -> None:
        if "\\x00" in secret:
            raise ValueError("bcrypt does not allow NULL bytes in password")

    def identify(self, hash: str) -> str | None:
        if ttw__bcrypt_known(hash):
            return "bcrypt"
        return None

    def hash(self, secret: str) -> str:
        self.ttw__check_secret(secret)
        return ttw__bcrypt_make(secret.encode("utf-8"), self.ttw__rounds, b"2b")

    def verify(self, secret: str, hash: str) -> bool:
        if not ttw__bcrypt_known(hash):
            raise ValueError("hash could not be identified")
        if hash[6:7] != "$" or not hash[4:6].isdigit():
            raise ValueError("malformed bcrypt hash (malformed cost field)")
        self.ttw__check_secret(secret)
        return ttw__bcrypt_check(secret.encode("utf-8"), hash)

    def needs_update(self, hash: str) -> bool:
        if not ttw__bcrypt_known(hash):
            raise ValueError("hash could not be identified")
        if hash.startswith("$2a$") and hash[28:29] not in ".Oeu":
            return True
        return self.ttw__fixed and hash[4:6] != f"{self.ttw__rounds:02d}"

    def verify_and_update(self, secret: str, hash: str) -> tuple[bool, str | None]:
        if not self.verify(secret, hash):
            return (False, None)
        if self.needs_update(hash):
            return (True, self.hash(secret))
        return (True, None)
"""

SOURCES = {
    "bcrypt_core": BCRYPT_CORE,
    "bcrypt": BCRYPT,
    "argon_core": ARGON_CORE,
    "pwdlib": PWDLIB,
    "passlib": PASSLIB,
}
