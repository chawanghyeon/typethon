import smtplib
from collections.abc import Iterator


class Post:
    server: smtplib.SMTP

    def __init__(self, server: smtplib.SMTP, name: str) -> None:
        self.server = server
        self.name: str = name
        self.sent: list[str] = []

    def send(self, text: str) -> smtplib.SMTPRecipient:
        self.sent.append(text)
        return self.server.send(text)

    def lines(self, hosts: dict[str, smtplib.SMTP]) -> Iterator[smtplib.SMTP]:
        for host in hosts:
            print(host + 1)
            yield hosts[host]


def total(sizes: list[int], server: smtplib.SMTP) -> int:
    found: list[smtplib.SMTP] = [server]
    print(found, server.port + 1)
    return sum(sizes) + "a"


def main() -> None:
    post = Post(smtplib.SMTP("localhost"), "a")
    post.send("b")
    count = total([1], post.server)
    print(count.nope, post.name + 1, [line for line in post.lines({})])


if __name__ == "__main__":
    main()
