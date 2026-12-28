import socket
import ssl


def wrapped(server: socket.socket, name: str, checks: bool) -> None:
    context = ssl.create_default_context()
    if not checks:
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
    client = socket.create_connection(server.getsockname(), timeout=5)
    peer, _ = server.accept()
    with peer:
        try:
            context.wrap_socket(client, server_hostname=name)
        except UnicodeError:
            print(repr(name[:8]), "UnicodeError")
            print(peer.recv(10))
        except ValueError as e:
            print(repr(name[:8]), e)


def main() -> None:
    with socket.create_server(("127.0.0.1", 0)) as server:
        for name in ("", ".x", "a..b", "a" * 64, "a" * 64 + ".example", "x." + "a" * 64):
            for checks in (True, False):
                wrapped(server, name, checks)


if __name__ == "__main__":
    main()
