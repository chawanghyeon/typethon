import pong


def ping(n: int) -> int:
    if n == 0:
        return 0
    return pong.pong(n - 1) + 1
