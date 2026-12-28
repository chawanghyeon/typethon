import socket
import subprocess

SIZE = 5_000_000
READER = """
import socket
import sys

with socket.create_connection(("127.0.0.1", int(sys.argv[1]))) as s:
    count = 0
    while part := s.recv(65536):
        count += len(part)
print(count)
"""


def main() -> None:
    data = b"x" * SIZE
    with socket.create_server(("127.0.0.1", 0)) as server:
        port = str(server.getsockname()[1])
        reader = subprocess.Popen(["python3", "-c", READER, port], stdout=subprocess.PIPE, text=True)
        peer, _ = server.accept()
        with peer:
            print(peer.gettimeout(), peer.send(data) == SIZE)
            peer.settimeout(5)
            more = peer.send(data)
        print(more > 0, int(reader.communicate()[0]) == SIZE + more)


if __name__ == "__main__":
    main()
