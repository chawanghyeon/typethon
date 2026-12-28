import hashlib
import hmac


def hashes() -> None:
    prefix = hashlib.sha256(b"version=1;")
    for part in ("alpha", "", "b\u00eata"):
        one = prefix.copy()
        one.update(part.encode("utf-8"))
        print(repr(part), one.hexdigest()[:24], one.name, one.digest_size, one.block_size)
    print(prefix.hexdigest() == hashlib.sha256(b"version=1;").hexdigest())
    small = hashlib.blake2b(b"k", digest_size=8, key=b"secret", salt=b"s", person=b"p")
    other = small.copy()
    other.update(b"ey")
    print(small.hexdigest(), other.hexdigest(), other.digest_size, other.name)


def marks() -> None:
    signer = hmac.new(b"key", b"POST\n", hashlib.sha256)
    for body in (b"", b"a=1"):
        one = signer.copy()
        one.update(body)
        print(one.hexdigest(), one.name)
    print(signer.hexdigest() == hmac.new(b"key", b"POST\n", hashlib.sha256).hexdigest())


def main() -> None:
    hashes()
    marks()


if __name__ == "__main__":
    main()
