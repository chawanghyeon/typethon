import hashlib
from hashlib import blake2b, blake2s


def lengths() -> None:
    for n in (0, 1, 3, 63, 64, 65, 127, 128, 129, 256, 1000):
        data = b"a" * n
        print(n, blake2b(data).hexdigest()[:32], blake2s(data).hexdigest()[:32])


def options() -> None:
    print(blake2b(b"abc").hexdigest())
    print(blake2s(b"abc").hexdigest())
    print(blake2b(b"abc", digest_size=20).hexdigest(), blake2s(b"abc", digest_size=1).digest())
    for data in (b"", b"message", b"x" * 128):
        keyed = hashlib.blake2b(data, key=b"secret", salt=b"salt", person=b"app", digest_size=16)
        small = hashlib.blake2s(data, key=b"secret", salt=b"salt", person=b"app", digest_size=16)
        print(keyed.hexdigest(), small.hexdigest())
    print(blake2b(key=b"k" * 64, salt=b"s" * 16, person=b"p" * 16).hexdigest())
    print(blake2s(key=b"k" * 32, salt=b"s" * 8, person=b"p" * 8).hexdigest())


def fields() -> None:
    h = blake2b(digest_size=32)
    for part in (b"one", b"two", b"three" * 60):
        h.update(part)
    print(h.name, h.digest_size, h.block_size, h.hexdigest(), len(h.digest()))
    print(h.digest() == blake2b(b"onetwo" + b"three" * 60, digest_size=32).digest())
    small = blake2s()
    small.update(b"\x00\xff" * 100)
    print(small.name, small.digest_size, small.block_size, small.hexdigest())


def refused() -> None:
    for size in (0, 65):
        try:
            print(blake2b(b"", digest_size=size).hexdigest())
        except ValueError as e:
            print(e)
    try:
        print(blake2s(b"", digest_size=33).hexdigest())
    except ValueError as e:
        print(e)
    try:
        print(blake2b(key=b"k" * 65).hexdigest())
    except ValueError as e:
        print(e)
    try:
        print(blake2s(salt=b"s" * 9).hexdigest())
    except ValueError as e:
        print(e)
    try:
        print(blake2b(person=b"p" * 17).hexdigest())
    except ValueError as e:
        print(e)


def main() -> None:
    lengths()
    options()
    fields()
    refused()


if __name__ == "__main__":
    main()
