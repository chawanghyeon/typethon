import base64
import binascii
from collections.abc import Callable

TEXTS = (
    *("", "=", "YQ", "YQ=", "YQ==", "YQ===", "YWI=", "YWI", "YWJj", "YWJj=", "YWJj==", "Y", "Y=", "YWJjZ"),
    *("YQ==Yg==", "YQ=x=", "Y Q = =", "YQ=\n=", "aGVsb9ZQ=", "nanI=#", "YQYQ=inf", "abcd=a", "YWI=YWI="),
    *("YQ==\n", "!YQ==", "YQ!==", "é", "-_+/"),
)
READERS: tuple[Callable[[str], bytes], ...] = (
    lambda t: binascii.a2b_base64(t, strict_mode=True),
    lambda t: binascii.a2b_base64(t.encode()),
    lambda t: base64.b64decode(t, validate=True),
    lambda t: base64.b64decode(t.encode(), altchars=b"-_"),
    lambda t: base64.b64decode(t, altchars=b"-_", validate=True),
    lambda t: base64.urlsafe_b64decode(t + "="),
)


def main() -> None:
    for text in TEXTS:
        print(repr(text))
        for read in READERS:
            try:
                print(read(text))
            except ValueError as e:
                print(type(e).__name__, e)


if __name__ == "__main__":
    main()
