import smtplib
import ssl
import subprocess
from email.message import EmailMessage
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from typethon import inout

SERVER = r"""
import base64
import socket

FEATURES = b"250-test\r\n250-SIZE 1000\r\n250-STARTTLS\r\n250-AUTH PLAIN LOGIN CRAM-MD5\r\n250 HELP\r\n"
ANSWERS = {
    "ehlo": FEATURES,
    "noop": b"250 nothing\r\n",
    "rset": b"250 reset\r\n",
    "help": b"214-one\r\n214 two\r\n",
    "vrfy": b"252 maybe\r\n",
    "quit": b"221 bye\r\n",
}


def proves(ask, mechanism, words):
    texts = [base64.b64decode(words[2]).decode()] if len(words) > 2 else [ask("334 PDFAdGVzdD4=")]
    if mechanism == "LOGIN":
        texts.append(ask("334 UGFzc3dvcmQ6"))
    return any(mechanism in text.split("\0") or text.startswith(mechanism + " ") for text in texts)


def talk(c):
    f = c.makefile("rb")

    def line():
        text = f.readline().decode("latin-1").rstrip("\r\n")
        print("C:", text)
        return text

    def ask(text):
        c.sendall(text.encode() + b"\r\n")
        return base64.b64decode(line()).decode()

    c.sendall(b"220 ready\r\n")
    while True:
        words = line().split(" ")
        word = words[0].lower()
        if word == "auth":
            c.sendall(b"235 welcome\r\n" if proves(ask, words[1], words) else b"535 no\r\n")
        elif word in ("mail", "rcpt"):
            c.sendall(b"550 unknown\r\n" if "bad" in words[1] else b"250 ok\r\n")
        elif word == "data":
            c.sendall(b"354 go on\r\n")
            text = ""
            while not text.endswith("\n."):
                text += "\n" + line()
            c.sendall(b"554 refused\r\n" if "reject" in text else b"250 queued\r\n")
        elif word == "starttls":
            c.sendall(b"220 go\r\n")
            c.recv(1)
            return
        else:
            c.sendall(ANSWERS.get(word, b"500 what\r\n"))
        if word in ("quit", ""):
            return


with socket.create_server(("127.0.0.1", 0)) as s:
    print(s.getsockname()[1], flush=True)
    for _ in range(4):
        c, _ = s.accept()
        with c:
            talk(c)
"""


def commands(port: int) -> None:
    server = smtplib.SMTP("127.0.0.1", port, "client.test", timeout=20)
    print(server.ehlo())
    print(server.esmtp_features, server.does_esmtp, server.has_extn("Size"), server.has_extn("nope"))
    print(server.noop(), server.help(), server.verify("Ann <ann@test>"), server.rset())
    try:
        server.docmd("noop", "a\r\nb")
    except ValueError as e:
        print(e)
    print(server.docmd("other"))
    print(server.quit())
    try:
        server.noop()
    except smtplib.SMTPServerDisconnected as e:
        print(repr(e))


def logins(port: int) -> None:
    with smtplib.SMTP(f"127.0.0.1:{port}", local_hostname="client.test", timeout=20.0) as server:
        for user in ("CRAM-MD5", "PLAIN", "LOGIN"):
            print(user, server.login(user, "secret"))
        print(server.login("LOGIN", "secret", initial_response_ok=False))
        try:
            server.login("nobody", "wrong")
        except smtplib.SMTPAuthenticationError as e:
            print(e, e.smtp_code, e.smtp_error)


def sent(server: inout[smtplib.SMTP], sender: str, receivers: list[str], text: str) -> None:
    try:
        print(server.sendmail(sender, receivers, text))
    except smtplib.SMTPRecipientsRefused as e:
        print("recipients", e, e.recipients)
    except smtplib.SMTPSenderRefused as e:
        print("sender", e, e.sender)
    except smtplib.SMTPDataError as e:
        print("data", e, repr(e))


def messages(port: int) -> None:
    with smtplib.SMTP("127.0.0.1", port, "client.test") as server:
        text = "Subject: a\n\n.one\n..two\r\nthree"
        sent(server, "ann@test", ["bob@test", "bad@test"], text)
        sent(server, "ann@test", ["bad@test"], text)
        sent(server, "bad@test", ["bob@test"], text)
        sent(server, "ann@test", ["bob@test"], "reject")
        print(server.sendmail("ann@test", "bob@test", b"Subject: b\r\n\r\nbytes\r\n"))
        msg = EmailMessage()
        msg["Subject"] = "Hello \u00e9"
        msg["From"] = "Ann <ann@test>"
        msg["To"] = "Bob <bob@test>, eve@test"
        msg["Bcc"] = "hidden@test"
        msg.set_content("From here\nto there\n")
        print(server.send_message(msg))
        print(msg["Bcc"], server.send_message(msg, to_addrs="eve@test"))
        both = MIMEMultipart("alternative", boundary="==")
        both["Subject"] = "two"
        both.attach(MIMEText("plain", "plain"))
        both.attach(MIMEText("<b>\u00e9</b>", "html", "utf-8"))
        print(server.send_message(both, "ann@test", ["bob@test"]))


def secured(port: int) -> None:
    context = ssl.create_default_context()
    print(context.check_hostname, context.verify_mode == ssl.CERT_REQUIRED)
    try:
        context.verify_mode = ssl.CERT_NONE
    except ValueError as e:
        print(e)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    with smtplib.SMTP("127.0.0.1", port, "client.test") as server:
        try:
            server.starttls(context=context)
        except OSError:
            print("no TLS")


def alone() -> None:
    print(smtplib.quoteaddr("Ann <ann@test>"), smtplib.quoteaddr("ann"), smtplib.quoteaddr("<>"))
    idle = smtplib.SMTP(local_hostname="client.test")
    print(repr(smtplib.quotedata(".a\n.b\r\nc\rd")), smtplib.SMTP_PORT, smtplib.SMTP_SSL_PORT)
    try:
        idle.sendmail("a@test", "b@test", "text")
    except smtplib.SMTPException as e:
        print(type(e).__name__, e)
    try:
        smtplib.SMTP("127.0.0.1", 1, "client.test", timeout=0)
    except ValueError as e:
        print(e)
    try:
        smtplib.SMTP("localhost:smtp", 0, "client.test")
    except OSError as e:
        print(e)
    print(smtplib.SMTPResponseException(1, b"x"), repr(smtplib.SMTPHeloError(2, b"y")))


def main() -> None:
    alone()
    server = subprocess.Popen(["python3", "-c", SERVER], stdout=subprocess.PIPE, text=True)
    assert server.stdout is not None
    port = int(server.stdout.readline())
    commands(port)
    logins(port)
    messages(port)
    secured(port)
    print(server.communicate()[0], server.returncode)


if __name__ == "__main__":
    main()
