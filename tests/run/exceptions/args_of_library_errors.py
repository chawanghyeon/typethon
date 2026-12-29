import http.client
import smtplib
import subprocess
import urllib.error
from xml.etree import ElementTree


def finished(command: str, captured: bool) -> None:
    done = subprocess.run(command, shell=True, capture_output=captured, text=True, check=False)
    try:
        done.check_returncode()
    except subprocess.CalledProcessError as e:
        print(repr(e), e.args)


def refused(kind: int) -> None:
    if kind == 0:
        raise smtplib.SMTPResponseException(550, b"no")
    if kind == 1:
        raise smtplib.SMTPAuthenticationError(535, b"bad login")
    if kind == 2:
        raise smtplib.SMTPSenderRefused(501, b"who", "me")
    raise smtplib.SMTPRecipientsRefused({"a@example.com": (550, b"unknown")})


def show(kind: int) -> None:
    try:
        refused(kind)
    except smtplib.SMTPSenderRefused as e:
        print("sender", repr(e), e.args)
    except smtplib.SMTPResponseException as e:
        print("answer", repr(e), e.args)
    except smtplib.SMTPRecipientsRefused as e:
        print("recipients", repr(e), e.args, e)


def main() -> None:
    try:
        subprocess.run(["false"], check=True)
    except subprocess.CalledProcessError as e:
        print(e.args)
    try:
        raise subprocess.TimeoutExpired(["sleep", "2"], 0.5)
    except subprocess.TimeoutExpired as e:
        print(e.args)
    finished("echo a; exit 3", True)
    finished("exit 4", False)
    for kind in range(4):
        show(kind)
    try:
        raise http.client.IncompleteRead(b"ab", 3)
    except http.client.IncompleteRead as e:
        print(repr(e), e.args)
    try:
        raise urllib.error.HTTPError("http://localhost", 404, "gone", http.client.HTTPMessage(), None)
    except urllib.error.HTTPError as e:
        print(e, f"{e.args}")
    try:
        ElementTree.fromstring("<a>")
    except ElementTree.ParseError as e:
        print(e.args)


if __name__ == "__main__":
    main()
