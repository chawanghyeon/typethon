import base64
import binascii
import hashlib
import hmac
import secrets
import uuid


def main() -> None:
    for size in (0, 3, 55, 64, 111, 128, 136, 144, 168, 300):
        data = bytes([(i * 7 + size) % 256 for i in range(size)])
        for name in ("md5", "sha1", "sha224", "sha256", "sha384", "sha512", "sha3_224", "sha3_256", "sha3_384", "sha3_512", "blake2b", "blake2s"):
            h = hashlib.new(name, data)
            print(size, h.name, h.digest_size, h.block_size, h.hexdigest())
        print(hashlib.shake_128(data).hexdigest(200), hashlib.shake_256(data).hexdigest(10))
        print(hmac.new(data, data, "sha256").hexdigest(), hmac.digest(data, b"x", "sha512").hex())
    h = hashlib.sha256(b"ab")
    k = h.copy()
    h.update(b"c")
    k.update(bytearray(b"d" * 200))
    print(h.hexdigest(), k.hexdigest())
    b = hashlib.blake2b(b"data", digest_size=20, key=b"key", salt=b"salt", person=b"me")
    c = hashlib.blake2s(b"data" * 50, digest_size=20, key=b"key", salt=b"salt", person=b"me")
    print(b.hexdigest(), c.hexdigest())
    print(hashlib.pbkdf2_hmac("sha256", b"password", b"salt", 1000).hex())
    print(hashlib.pbkdf2_hmac("sha512", b"password", b"salt", 10, 100).hex())
    m = hmac.new(b"key", digestmod=hashlib.sha1)
    m.update(b"hello")
    n = m.copy()
    n.update(b"!")
    print(m.name, m.digest_size, m.block_size, m.hexdigest(), n.hexdigest())
    print(hmac.compare_digest("a", "a"), hmac.compare_digest(b"a", b"ab"))
    for size in range(12):
        raw = bytes([250 - i * 31 % 250 for i in range(size)])
        print(base64.b64encode(raw), base64.urlsafe_b64encode(raw), base64.b32encode(raw), base64.b85encode(raw), base64.a85encode(raw, adobe=True), base64.b32hexencode(raw))
        print(base64.b64decode(base64.b64encode(raw)) == raw, base64.b32decode(base64.b32encode(raw)) == raw, base64.b85decode(base64.b85encode(raw)) == raw, base64.a85decode(base64.a85encode(raw)) == raw)
    print(base64.encodebytes(b"x" * 100), base64.b16encode(b"\xff\x01"), base64.b16decode("ff01", True))
    print(hex(binascii.crc32(b"hello")), binascii.crc32(b"lo", binascii.crc32(b"hel")) == binascii.crc32(b"hello"))
    print(len(secrets.token_hex(8)), len(secrets.token_urlsafe(16)), secrets.randbelow(1), secrets.choice([5]), secrets.randbits(5) < 32)
    u = uuid.UUID("{12345678-1234-5678-9234-567812345678}")
    print(u, repr(u), u.fields, u.clock_seq, u.node, u.variant, u.version, u.urn, u.bytes_le, hash(u), u.hex)
    print(uuid.uuid5(uuid.NAMESPACE_DNS, "python.org"), uuid.uuid3(uuid.NAMESPACE_URL, "http://x"), uuid.uuid4().version)
    print(uuid.UUID(int=5), uuid.UUID(bytes=b"\x12\x34\x56\x78" * 4) < u, uuid.UUID(fields=u.fields) == u, uuid.UUID(bytes_le=u.bytes_le) == u)
    print(sorted({uuid.NAMESPACE_X500: 1, uuid.NAMESPACE_DNS: 2}), uuid.uuid1().version, {uuid.NAMESPACE_X500, uuid.NAMESPACE_DNS, uuid.NAMESPACE_OID})
    try:
        uuid.UUID("12")
    except ValueError as e:
        print(e)


if __name__ == "__main__":
    main()
