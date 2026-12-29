import socket


def packed(text: str) -> None:
    try:
        print(text, socket.inet_aton(text), socket.inet_ntoa(socket.inet_aton(text)))
    except OSError as e:
        print(text, e)


def family_of(text: str) -> str:
    for name, family in (("v4", socket.AF_INET), ("v6", socket.AF_INET6)):
        try:
            return f"{name} {socket.inet_ntop(family, socket.inet_pton(family, text))}"
        except OSError as e:
            print(name, e)
    return "neither"


def lengths() -> None:
    try:
        print(socket.inet_ntoa(b"\x01\x02"))
    except OSError as e:
        print(e)
    for family, data in ((int(socket.AF_INET), b"\x01"), (int(socket.AF_INET6), b"\x01\x02"), (9999, b"\x01\x02")):
        try:
            print(socket.inet_ntop(family, data))
        except ValueError as e:
            print(e)
    try:
        print(socket.inet_pton(socket.AF_INET, "127.0.0.1\x00"))
    except ValueError as e:
        print(e)


def names() -> None:
    print(socket.gethostbyname("127.0.0.1"), socket.gethostbyname("localhost"), socket.gethostbyname(""))
    print(socket.getfqdn("127.0.0.1"))
    try:
        raise socket.gaierror("no such name")
    except OSError as e:
        print(isinstance(e, socket.gaierror), e)


def main() -> None:
    for text in ("127.0.0.1", "10.1", "256.1.1.1", "text"):
        packed(text)
    for text in ("192.168.0.1", "::1", "2001:db8:0:0:0:0:0:1", "nothing"):
        print(family_of(text))
    lengths()
    names()


if __name__ == "__main__":
    main()
