import base64
import hmac
import os
import random
import tempfile

MISSING = "TYPETHON_NO_SUCH_VARIABLE"


def seeded(seed: int | None) -> bool:
    random.seed(seed)
    first = random.random()
    random.seed(seed)
    return first == random.random()


def looked_up(other: str | None) -> tuple[str | None, str | None]:
    return os.getenv(MISSING, other), os.environ.get(MISSING, other)


def names(folder: str | None) -> list[str]:
    return sorted(os.listdir(folder))


def coded(data: bytes, others: bytes | None) -> tuple[bytes, bytes]:
    text = base64.b64encode(data, others)
    return text, base64.b64decode(text, others)


def signed(message: bytes | None) -> str:
    return hmac.new(b"key", message, "sha256").hexdigest()


def main() -> None:
    print(seeded(None), seeded(3))
    print(looked_up(None), looked_up("other"))
    print(os.getenv(MISSING, None), os.getenv("PATH", None) is not None)
    with tempfile.TemporaryDirectory() as folder:
        os.mkdir(os.path.join(folder, "one"))
        before = os.getcwd()
        os.chdir(folder)
        print(names(None), names(folder), names("one"), os.listdir(None))
        os.chdir(before)
    print(coded(b"\xfb\xff", None), coded(b"\xfb\xff", b"-_"))
    print(signed(None) == signed(b""), signed(b"text") == signed(b""))


if __name__ == "__main__":
    main()
