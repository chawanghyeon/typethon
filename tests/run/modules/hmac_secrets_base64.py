import base64
import hashlib
import hmac
import secrets


def main() -> None:
    print(hmac.new(b"key", b"The quick brown fox", "sha256").hexdigest())
    print(hmac.new(b"k" * 100, b"msg", "md5").hexdigest())
    print(hmac.new(b"key", b"msg", hashlib.sha512).hexdigest())
    print(hmac.digest(b"key", b"msg", "sha1").hex())
    mac = hmac.new(b"key", b"part one ", digestmod="sha384")
    mac.update(b"part two")
    print(mac.hexdigest(), mac.name, mac.digest_size, mac.block_size)
    print(hmac.compare_digest("abc", "abc"), hmac.compare_digest(b"abc", b"abd"))
    print(secrets.compare_digest("same", "same"), secrets.compare_digest("same", "other"))
    print(len(secrets.token_hex(8)), len(secrets.token_bytes(5)), 0 <= secrets.randbelow(10) < 10)
    print(len(secrets.token_urlsafe(32)), len(secrets.token_hex()), len(secrets.token_bytes()))
    print(base64.b64encode(b"any carnal pleas"))
    print(base64.b64encode(b"any carnal pleasu"))
    print(base64.b64encode(b"any carnal pleasur"))
    print(base64.b64encode(b""), base64.b64encode(b"\xfb\xff"), base64.b64encode(b"\xfb\xff", b"-_"))
    print(base64.b64decode("YW55IGNhcm5hbCBwbGVhcw=="))
    print(base64.b64decode(b"YQ=="), base64.b64decode("YWI="), base64.b64decode(""))
    print(base64.b64decode("YW5y\nYQ=="), base64.b64decode("YW5yYQ==", validate=True))
    print(base64.urlsafe_b64encode(b"\xfb\xff\xfe"), base64.standard_b64encode(b"\xfb\xff\xfe"))
    print(base64.urlsafe_b64decode("-__-"), base64.standard_b64decode(b"+//+"))
    print(base64.b16encode(b"\x00\xffab"), base64.b16decode("00FF6162"), base64.b16decode(b"00ff", casefold=True))
    for bad in ["abc", "a"]:
        try:
            base64.b64decode(bad)
        except ValueError:
            print("bad base64")
    try:
        base64.b64decode("YQ==!", validate=True)
    except ValueError:
        print("not base64")
    try:
        base64.b16decode("0g")
    except ValueError:
        print("not base16")
    try:
        secrets.randbelow(0)
    except ValueError:
        print("no bound")


if __name__ == "__main__":
    main()
