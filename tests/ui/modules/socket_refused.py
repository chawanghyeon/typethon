import socket
import ssl


def secured(sock: ssl.SSLSocket) -> None:
    print(ssl.wrap_socket)


def main() -> None:
    print(socket.getaddrinfo("localhost", 80))


if __name__ == "__main__":
    main()
