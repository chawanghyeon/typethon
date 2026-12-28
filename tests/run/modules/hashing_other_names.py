import hashlib
import hmac


def main() -> None:
    for name in ["sha256", "SHA-256", "SHA2-256", "SHA-1", "sha2-224", "SHA2-512", "sha-384", "MD5"]:
        digest = hashlib.new(name, b"abc")
        print(name, digest.name, digest.digest_size, digest.block_size, digest.hexdigest()[:16])
    for name in ["sha-", "sha2", "sha-257"]:
        try:
            print(hashlib.new(name, b"abc").name)
        except ValueError as e:
            print(e)
    print(hashlib.pbkdf2_hmac("SHA-256", b"password", b"salt", 2).hex())
    keyed = hmac.new(b"key", b"text", "SHA2-256")
    print(keyed.name, keyed.digest_size, keyed.hexdigest())
    print(hmac.digest(b"key", b"text", "sha-1").hex())


if __name__ == "__main__":
    main()
