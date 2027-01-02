import os
import socket
import tempfile


def lines_of(server: socket.socket) -> None:
    peer, address = server.accept()
    with peer, peer.makefile("r", encoding="utf-8") as reader, peer.makefile("wb") as writer:
        print(address[0], reader.mode, writer.writable())
        for line in reader:
            writer.write(line.upper().encode())
        writer.flush()


def by_files() -> None:
    with socket.create_server(("127.0.0.1", 0)) as server:
        with socket.create_connection(server.getsockname(), timeout=5) as client:
            client.sendall("one\nzwei ü\nthree".encode())
            client.shutdown(socket.SHUT_WR)
            lines_of(server)
            with client.makefile("rb") as answer:
                print(answer.readline(), answer.read())
            print(client.timeout, client.gettimeout())


def by_pair() -> None:
    first, second = socket.socketpair()
    with first, second:
        first.sendall(bytearray(b"ping"))
        room = bytearray(6)
        print(second.recv_into(room), room)
        print(first.family == socket.AF_UNIX, first.type is socket.SOCK_STREAM, first.proto)
        twin = first.dup()
        first.close()
        twin.sendall(b"still")
        print(second.recv(10), first.fileno())
        number = twin.detach()
        print(twin.fileno(), number > 2)
        os.close(number)
        print(second.recv(10))


def addresses() -> None:
    found = socket.getaddrinfo("127.0.0.1", 80, type=socket.SOCK_STREAM)
    print(found[0][4][0], found[0][4][1], found[0][:3])
    for family, kind, _, _, address in socket.getaddrinfo("::1", "443", type=socket.SOCK_DGRAM):
        print(family.name, kind.name, address, address[:2])
    try:
        socket.getaddrinfo("127.0.0.1", 80, socket.AF_INET6)
    except socket.gaierror as e:
        print(type(e).__name__, e.errno != 0)
    print(socket.htons(80), socket.ntohl(socket.htonl(123456)), socket.inet_pton(socket.AF_INET6, "::1"))


def shown() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        print(repr(sock).replace(f"fd={sock.fileno()}", "fd=N").replace(str(port), "PORT"))
    print(repr(sock))


def by_path() -> None:
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "s")
        with socket.socket(socket.AF_UNIX) as server, socket.socket(socket.AF_UNIX) as client:
            server.bind(path)
            server.listen()
            client.connect(path)
            print(client.connect_ex(path) != 0)


def wrong() -> None:
    sock = socket.socket()
    sock.close()
    sock.close()
    for step in range(3):
        try:
            if step == 0:
                sock.send(b"x")
            elif step == 1:
                socket.create_server(("127.0.0.1", 0), dualstack_ipv6=True)
            else:
                socket.socket().sendall(b"x")
        except (OSError, ValueError, OverflowError) as e:
            print(type(e).__name__, e if step != 2 else "")


def main() -> None:
    by_files()
    by_pair()
    addresses()
    shown()
    by_path()
    wrong()


if __name__ == "__main__":
    main()
