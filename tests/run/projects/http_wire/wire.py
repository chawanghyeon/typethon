import socket


def listener() -> socket.socket:
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.bind(("127.0.0.1", 0))
    server.listen(8)
    server.settimeout(1.0)
    return server


def address(server: socket.socket) -> str:
    return f"http://127.0.0.1:{server.getsockname()[1]}"


def arrived(server: socket.socket, start: str) -> list[str]:
    try:
        peer, _ = server.accept()
    except TimeoutError:
        return ["nothing was sent"]
    peer.settimeout(0.5)
    head = peer.recv(65536).decode("latin-1").partition("\r\n\r\n")[0]
    peer.close()
    return [line for line in head.replace("\r\n ", "<fold> ").split("\r\n") if line.startswith(start)]
