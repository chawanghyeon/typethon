import socket
from email.message import EmailMessage
from email.mime.text import MIMEText
from http.client import HTTPConnection


def renamed(port: int, host: str) -> None:
    conn = HTTPConnection("127.0.0.1", port)
    conn.connect()
    conn.host = host
    try:
        conn.request("GET", "/")
        print("sent")
    except ValueError as e:
        print(str(e).replace(str(port), "PORT"))
    conn.close()


def mailed(value: str) -> None:
    message = MIMEText("hi")
    message["X-Note"] = value
    try:
        print(message.as_string().splitlines()[3:5])
    except Exception as e:
        print(type(e).__name__, e)


def main() -> None:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        port = listener.getsockname()[1]
        for host in ("a\r\nX: 1", "a\nX", "a\rX", "plain"):
            renamed(port, host)
    for value in ("a\rb", "a\nb", "a\r\n b", "a\r", "plain"):
        mailed(value)
    modern = EmailMessage()
    for value in ("a\rb", "a\nb"):
        try:
            modern["X-Note"] = value
        except ValueError as e:
            print(e)


if __name__ == "__main__":
    main()
