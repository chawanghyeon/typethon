from typethon.middle.natives import Library, Native, Natives
from typethon.middle.types import BYTES, INT

NATIVES: Natives = {
    "bcrypt_hash": (Native((BYTES, BYTES), BYTES, "tt_bcrypt_hash"),),
    "bcrypt_salt": (Native((BYTES, INT, BYTES), BYTES, "tt_bcrypt_salt"),),
    "argon2": (Native((BYTES, BYTES, BYTES, BYTES, *(INT,) * 6), BYTES, "tt_argon2_hash"),),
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
        {"PwdlibError": "PwdlibError", "UnknownHashError": "UnknownHashError"},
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

BCRYPT_CORE = """
def ttw__bcrypt_make(password: bytes, rounds: int, prefix: bytes) -> str:
    raw: bytes = ttw__native_random_bytes(16)
    setting: bytes = ttw__native_bcrypt_salt(raw, rounds, prefix)
    done: bytes = ttw__native_bcrypt_hash(password, setting)
    return done.decode("ascii")


def ttw__bcrypt_check(password: bytes, hashed: str) -> bool:
    expected: bytes = hashed.encode("ascii")
    done: bytes = ttw__native_bcrypt_hash(password, expected)
    return ttw__native_equal(done, expected)


def ttw__bcrypt_known(hashed: str) -> bool:
    return hashed.startswith("$2a$") or hashed.startswith("$2b$") or hashed.startswith("$2y$")
"""

BCRYPT = f"""
def _bcrypt_gensalt(rounds: int = 12, prefix: bytes = b"2b") -> bytes:
    raw: bytes = ttw__native_random_bytes(16)
    return ttw__native_bcrypt_salt(raw, rounds, prefix)


def _bcrypt_hashpw(password: bytes, salt: bytes) -> bytes:
    if len(password) > 72:
        raise ValueError("{TOO_LONG}")
    return ttw__native_bcrypt_hash(password, salt)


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
        return (True, ttw__native_b64_decode(padded, b"+/", True))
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


def ttw__argon_check(password: bytes, encoded: str) -> bool:
    parts = encoded.split("$")
    if (len(parts) != 5 and len(parts) != 6) or parts[0] != "":
        return False
    version = 16
    shift = 0
    if len(parts) == 6:
        shift = 1
        found, version = ttw__argon_field(parts[2], "v")
        if not found:
            return False
    settings = parts[2 + shift].split(",")
    if len(settings) != 3:
        return False
    ok_m, memory = ttw__argon_field(settings[0], "m")
    ok_t, time = ttw__argon_field(settings[1], "t")
    ok_p, lanes = ttw__argon_field(settings[2], "p")
    kind = ttw__argon_kind(parts[1])
    if not (ok_m and ok_t and ok_p) or kind < 0:
        return False
    ok_s, salt = ttw__argon_unb64(parts[3 + shift])
    ok_h, expected = ttw__argon_unb64(parts[4 + shift])
    if not (ok_s and ok_h):
        return False
    tag: bytes = b""
    try:
        tag = ttw__native_argon2(password, salt, b"", b"", time, memory, lanes, len(expected), kind, version)
    except ValueError:
        return False
    return ttw__native_equal(tag, expected)
"""

PWDLIB = """
class PwdlibError(Exception):
    pass


class UnknownHashError(PwdlibError):
    pass


class Argon2Hasher:
    def __init__(self, time_cost: int = 3, memory_cost: int = 65536, parallelism: int = 4) -> None:
        self.time_cost = time_cost
        self.memory_cost = memory_cost
        self.parallelism = parallelism

    def hash(self, password: str) -> str:
        return ttw__argon_make(password.encode("utf-8"), "argon2id", self.time_cost, self.memory_cost, self.parallelism)

    def verify(self, password: str, hash: str) -> bool:
        return ttw__argon_check(password.encode("utf-8"), hash)

    def identify(self, hash: str) -> bool:
        return hash.startswith("$argon2")


class BcryptHasher:
    def __init__(self, rounds: int = 12) -> None:
        self.rounds = rounds

    def hash(self, password: str) -> str:
        return ttw__bcrypt_make(password.encode("utf-8"), self.rounds, b"2b")

    def verify(self, password: str, hash: str) -> bool:
        return ttw__bcrypt_check(password.encode("utf-8"), hash)

    def identify(self, hash: str) -> bool:
        return ttw__bcrypt_known(hash)


class PasswordHash:
    def __init__(self, first: str, second: str, argon: Argon2Hasher, bcrypt_hasher: BcryptHasher) -> None:
        self.first = first
        self.second = second
        self.argon = argon
        self.bcrypt_hasher = bcrypt_hasher

    @staticmethod
    def recommended() -> "PasswordHash":
        return PasswordHash("argon2", "", Argon2Hasher(), BcryptHasher())

    def claims(self, name: str, hash: str) -> bool:
        if name == "argon2":
            return self.argon.identify(hash)
        if name == "bcrypt":
            return self.bcrypt_hasher.identify(hash)
        return False

    def scheme(self, hash: str) -> str:
        if self.claims(self.first, hash):
            return self.first
        if self.claims(self.second, hash):
            return self.second
        raise UnknownHashError("This hash can't be identified.")

    def hash(self, password: str) -> str:
        if self.first == "bcrypt":
            return self.bcrypt_hasher.hash(password)
        return self.argon.hash(password)

    def verify(self, password: str, hash: str) -> bool:
        if self.scheme(hash) == "argon2":
            return self.argon.verify(password, hash)
        return self.bcrypt_hasher.verify(password, hash)

    def verify_and_update(self, password: str, hash: str) -> tuple[bool, str | None]:
        found = self.scheme(hash)
        if not self.verify(password, hash):
            return (False, None)
        if found != self.first:
            return (True, self.hash(password))
        return (True, None)
"""

PASSLIB = """
class CryptContext:
    def __init__(self, schemes: list[str], deprecated: str = "auto", bcrypt__rounds: int = 12) -> None:
        if len(schemes) == 0:
            raise ValueError("at least one scheme must be specified")
        for scheme in schemes:
            if scheme != "bcrypt":
                raise ValueError(f"unsupported scheme '{scheme}': typethon hashes with bcrypt only")
        self.rounds = bcrypt__rounds

    def check_secret(self, secret: str) -> None:
        if "\\x00" in secret:
            raise ValueError("bcrypt does not allow NULL bytes in password")

    def identify(self, hash: str) -> str | None:
        if ttw__bcrypt_known(hash):
            return "bcrypt"
        return None

    def hash(self, secret: str) -> str:
        self.check_secret(secret)
        return ttw__bcrypt_make(secret.encode("utf-8"), self.rounds, b"2b")

    def verify(self, secret: str, hash: str) -> bool:
        if not ttw__bcrypt_known(hash):
            raise ValueError("hash could not be identified")
        self.check_secret(secret)
        return ttw__bcrypt_check(secret.encode("utf-8"), hash)

    def needs_update(self, hash: str) -> bool:
        return False

    def verify_and_update(self, secret: str, hash: str) -> tuple[bool, str | None]:
        if not self.verify(secret, hash):
            return (False, None)
        return (True, None)
"""

SOURCES = {
    "bcrypt_core": BCRYPT_CORE,
    "bcrypt": BCRYPT,
    "argon_core": ARGON_CORE,
    "pwdlib": PWDLIB,
    "passlib": PASSLIB,
}
