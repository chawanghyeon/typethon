import http.client
import socket
import ssl
import sys


def loose() -> ssl.SSLContext:
    context = ssl.create_default_context()
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    return context


def raw(port: int, context: ssl.SSLContext, name: str) -> None:
    with socket.create_connection(("127.0.0.1", port), timeout=5) as sock:
        with context.wrap_socket(sock, server_hostname=name) as tls:
            tls.sendall(b"GET / HTTP/1.1\r\nHost: a\r\nConnection: close\r\n\r\n")
            data = b""
            while part := tls.recv(1000):
                data += part
            print(data.endswith(b"hello"))


def asked(port: int, context: ssl.SSLContext | None) -> None:
    conn = http.client.HTTPSConnection("localhost", port, timeout=5, context=context)
    try:
        conn.request("GET", "/")
        r = conn.getresponse()
        print(r.status, r.read())
        conn.request("GET", "/")
        print(conn.getresponse().read())
    except ssl.SSLCertVerificationError as e:
        print("refused", "certificate verify failed" in str(e))
    conn.close()


def main() -> None:
    port = int(sys.argv[1])
    asked(port, None)
    asked(port, loose())
    raw(port, loose(), "localhost")
    try:
        raw(port, ssl.create_default_context(), "localhost")
    except ssl.SSLError as e:
        print("refused", isinstance(e, OSError))


if __name__ == "__main__":
    main()
