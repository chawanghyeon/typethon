import hashlib


def main() -> None:
    for name in ["md5", "sha1", "sha224", "sha256", "sha384", "sha512"]:
        print(name, hashlib.new(name, b"abc").hexdigest())
    h = hashlib.sha256()
    h.update(b"hello ")
    h.update(b"world")
    print(h.hexdigest(), h.digest_size, h.block_size, h.name)
    print(h.digest().hex() == h.hexdigest())
    print(hashlib.sha1(b"").hexdigest())
    print(hashlib.md5(b"x" * 1000).hexdigest())
    print(hashlib.sha512(b"y" * 129).hexdigest())
    print(hashlib.sha384(b"z" * 111).hexdigest())
    print(hashlib.sha224(b"abc").digest_size, hashlib.sha512(b"").block_size, hashlib.md5().name)
    print(hashlib.new("SHA256", b"abc").name)
    print(hashlib.pbkdf2_hmac("sha256", b"password", b"salt", 2).hex())
    print(hashlib.pbkdf2_hmac("sha1", b"password", b"salt", 3, 5).hex())
    print(hashlib.pbkdf2_hmac("sha512", b"pw", b"s" * 200, 2, 100).hex())
    try:
        hashlib.new("nonsense")
    except ValueError:
        print("unsupported")
    try:
        hashlib.pbkdf2_hmac("sha256", b"pw", b"salt", 0)
    except ValueError:
        print("no iterations")


if __name__ == "__main__":
    main()
