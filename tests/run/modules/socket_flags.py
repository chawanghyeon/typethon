import socket


def without_waiting() -> None:
    with socket.create_server(("127.0.0.1", 0)) as server:
        client = socket.create_connection(server.getsockname())
        peer, _ = server.accept()
        print(peer.gettimeout())
        try:
            print(peer.recv(1, socket.MSG_DONTWAIT))
        except BlockingIOError:
            print("nothing yet")
        client.sendall(b"now")
        print(peer.recv(3))
        client.close()
        peer.close()


def with_a_limit() -> None:
    with socket.create_server(("127.0.0.1", 0)) as server:
        client = socket.create_connection(server.getsockname())
        peer, _ = server.accept()
        peer.settimeout(0.05)
        try:
            print(peer.recv(1, socket.MSG_DONTWAIT))
        except TimeoutError as e:
            print(e)
        client.close()
        peer.close()


def the_whole() -> None:
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    client = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    client.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 200000)
    client.connect(server.getsockname())
    peer, _ = server.accept()
    client.setblocking(False)
    sent = client.send(b"x" * 100000)
    print(sent > 4096, len(peer.recv(sent, socket.MSG_WAITALL)) == sent)
    client.setblocking(True)
    client.sendall(b"end")
    client.close()
    print(peer.recv(10, socket.MSG_WAITALL))
    peer.close()
    server.close()


def main() -> None:
    without_waiting()
    with_a_limit()
    the_whole()


if __name__ == "__main__":
    main()
