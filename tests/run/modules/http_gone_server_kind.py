import http.client
import socket


def main() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        conn = http.client.HTTPConnection("127.0.0.1", listener.getsockname()[1], timeout=2)
        conn.request("GET", "/")
        peer, _ = listener.accept()
        print(peer.recv(65536).startswith(b"GET / HTTP/1.1\r\n"))
        peer.close()
        try:
            conn.getresponse()
        except Exception as e:
            print(type(e).__name__, e)
            print("status line", isinstance(e, http.client.BadStatusLine))
            print("http", isinstance(e, http.client.HTTPException))
            print("reset", isinstance(e, ConnectionResetError))
        conn.close()


if __name__ == "__main__":
    main()
