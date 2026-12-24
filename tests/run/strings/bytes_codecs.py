def main() -> None:
    s = "héllo, 世界 😀"
    e = s.encode()
    x = "x"
    empty = ""
    print(e, len(e), e.decode() == s)
    print(s.encode("utf-8"), "abc".encode("ascii"), "café".encode("latin-1"), x.encode("UTF8"))
    print("héllo".encode("ascii", errors="ignore"), "héllo".encode("ascii", "replace"))
    print("né世🙂.".encode("ascii", "xmlcharrefreplace"), "é世".encode("latin-1", "xmlcharrefreplace"))
    print("世界x".encode("latin-1", errors="replace"), "é世".encode("latin-1", errors="ignore"))
    print(b"caf\xe9".decode("latin-1"), b"\xc3\xa9".decode("utf-8"), b"a\xffb".decode("utf-8", errors="replace"))
    print(
        b"a\xffb".decode(errors="ignore"),
        b"ab\xe4\xb8".decode(errors="replace"),
        b"\xed\xa0\x80z".decode(errors="replace"),
    )
    print(
        b"\xf0\x9f\x98\x80".decode(), b"\xf4\x90\x80\x80".decode(errors="replace"), b"\xc0\x80".decode(errors="ignore")
    )
    print(b"ab\xe9".decode("ascii", "replace"), b"ab\xe9".decode("ascii", "ignore"), b"".decode(), empty.encode())
    try:
        print("héllo".encode("ascii"))
    except UnicodeEncodeError as err:
        print("encode", err)
    try:
        print("ab世界".encode("latin-1"))
    except UnicodeEncodeError as err:
        print("encode", err)
    try:
        print("a😀".encode("ascii"))
    except UnicodeError as err:
        print("encode", err)
    try:
        print(b"a\xffb".decode())
    except UnicodeDecodeError as err:
        print("decode", err)
    try:
        print(b"ab\xe4\xb8".decode())
    except UnicodeDecodeError as err:
        print("decode", err)
    try:
        print(b"\xe4\xb8a".decode())
    except ValueError as err:
        print("decode", err)
    try:
        print(b"\xc3".decode())
    except UnicodeDecodeError as err:
        print("decode", err)
    try:
        print(b"ab\xe9".decode("ascii"))
    except UnicodeDecodeError as err:
        print("decode", err)


if __name__ == "__main__":
    main()
