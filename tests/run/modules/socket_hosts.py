import socket
from socket import error, timeout


def raised(kind: int) -> None:
    if kind == 0:
        raise socket.herror("unknown host")
    if kind == 1:
        raise socket.gaierror("no such name")
    if kind == 2:
        raise socket.timeout("timed out")
    raise socket.error("broken")


def caught(kind: int) -> str:
    try:
        raised(kind)
    except socket.herror as e:
        return f"herror {e}"
    except socket.gaierror as e:
        return f"gaierror {e}"
    except timeout as e:
        return f"timeout {type(e).__name__} {e}"
    except error as e:
        return f"error {type(e).__name__} {e}"
    return "nothing"


def host_of(address: str) -> str | None:
    try:
        found = socket.gethostbyaddr(address)
        return found[0]
    except (socket.herror, socket.gaierror, socket.timeout, OSError):
        return None


def main() -> None:
    print([caught(kind) for kind in range(4)])
    print(socket.gethostbyaddr("127.0.0.1"))
    print(host_of("127.0.0.1"), host_of("::1"), host_of(""))
    print(socket.gethostbyname_ex("127.0.0.1"))
    name, aliases, addresses = socket.gethostbyname_ex("localhost")
    print(name, aliases, addresses)
    print(socket.getfqdn("127.0.0.1"))


if __name__ == "__main__":
    main()
