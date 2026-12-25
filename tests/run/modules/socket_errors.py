import errno
import socket


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def refused(port: int) -> None:
    try:
        socket.create_connection(("127.0.0.1", port), timeout=2)
    except ConnectionRefusedError as e:
        print(type(e).__name__, e.errno == errno.ECONNREFUSED)
    with socket.socket() as sock:
        print(sock.connect_ex(("127.0.0.1", port)) == errno.ECONNREFUSED)


def in_use() -> None:
    with socket.socket() as first, socket.socket() as second:
        first.bind(("127.0.0.1", 0))
        first.listen()
        try:
            second.bind(first.getsockname())
        except OSError as e:
            print(e.errno == errno.EADDRINUSE)


def silent() -> None:
    with socket.create_server(("127.0.0.1", 0)) as server:
        with socket.create_connection(server.getsockname()) as client:
            client.settimeout(0.05)
            try:
                client.recv(1)
            except socket.timeout as e:
                print(type(e).__name__, e)
            client.setblocking(False)
            try:
                client.recv(1)
            except BlockingIOError as e:
                print(type(e).__name__, e.errno == errno.EAGAIN)


def closed() -> None:
    sock = socket.socket()
    sock.close()
    try:
        sock.send(b"x")
    except socket.error as e:
        print(e)


def wrong() -> None:
    with socket.socket() as sock:
        try:
            sock.bind(("127.0.0.1", 70000))
        except OverflowError as e:
            print(e)
        try:
            sock.settimeout(-1)
        except ValueError as e:
            print(e)


def main() -> None:
    refused(free_port())
    in_use()
    silent()
    closed()
    wrong()


if __name__ == "__main__":
    main()
