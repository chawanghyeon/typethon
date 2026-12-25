import socket


def patient(seconds: float) -> None:
    socket.setdefaulttimeout(seconds)


def waits() -> float | None:
    return socket.getdefaulttimeout()
