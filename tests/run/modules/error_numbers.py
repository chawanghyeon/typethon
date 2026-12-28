import asyncio
import errno
import socket
import tempfile


def lookup() -> None:
    try:
        found = socket.getaddrinfo("not a number", 80, socket.AF_INET, socket.SOCK_STREAM, 0, socket.AI_NUMERICHOST)
        print(len(found))
    except socket.gaierror as e:
        print(type(e).__name__, e)
        print(e.errno, e.strerror, e.filename)


def described(e: OSError) -> str:
    return f"{type(e).__name__} {e.errno} {e.strerror}"


def taken() -> None:
    with socket.create_server(("127.0.0.1", 0)) as first:
        port = first.getsockname()[1]
        try:
            with socket.create_server(("127.0.0.1", port)):
                print("two servers")
        except OSError as e:
            print(e.errno == errno.EADDRINUSE, described(e).replace(str(port), "PORT"))


def before_the_start() -> None:
    with tempfile.TemporaryFile() as f:
        try:
            f.seek(-1)
        except OSError as e:
            print(described(e))


async def refused() -> None:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    try:
        await asyncio.open_connection("127.0.0.1", port)
    except OSError as e:
        print(e.errno == errno.ECONNREFUSED, described(e).replace(str(port), "PORT"))


def main() -> None:
    lookup()
    taken()
    before_the_start()
    asyncio.run(refused())


if __name__ == "__main__":
    main()
