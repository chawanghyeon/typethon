import smtplib
import socket
import subprocess

SERVER = """
import socket

with socket.create_server(("127.0.0.1", 0)) as s:
    print(s.getsockname()[1], flush=True)
    c, _ = s.accept()
    with c:
        print(c.recv(10))
"""


def given(seconds: int | float | None) -> None:
    try:
        socket.setdefaulttimeout(seconds)
        print(seconds, socket.getdefaulttimeout())
    except (ValueError, OverflowError) as e:
        print(seconds, type(e).__name__, e)


def late() -> None:
    server = subprocess.Popen(["python3", "-c", SERVER], stdout=subprocess.PIPE, text=True)
    assert server.stdout is not None
    port = int(server.stdout.readline())
    socket.setdefaulttimeout(0.2)
    try:
        smtplib.SMTP("127.0.0.1", port, "client.test")
    except smtplib.SMTPServerDisconnected as e:
        print(e)
    print(server.communicate()[0])


def main() -> None:
    print(socket.getdefaulttimeout())
    for seconds in (2.0, 0.5, 0.12345678912, 1e-12, 3600.25):
        given(seconds)
    given(None)
    for seconds in (-1.0, -0.5, float("nan"), float("inf"), 1e30):
        given(seconds)
    print(socket.getdefaulttimeout())
    late()


if __name__ == "__main__":
    main()
