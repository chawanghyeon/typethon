import socket


def bound() -> socket.socket:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("127.0.0.1", 0))
    sock.settimeout(5)
    return sock


def main() -> None:
    inbox = bound()
    first = bound()
    second = bound()
    first.sendto(b"one", inbox.getsockname())
    second.sendto(b"two", inbox.getsockname())
    data, sender = inbox.recvfrom(0)
    print(data, sender == first.getsockname())
    print(inbox.recv(0), inbox.recvfrom(3, socket.MSG_PEEK)[0])
    data, sender = inbox.recvfrom(10)
    print(data, sender == second.getsockname())
    inbox.close()
    first.close()
    second.close()


if __name__ == "__main__":
    main()
