from typing import NoReturn


class Stopped(Exception):
    pass


def stop(why: str) -> NoReturn:
    raise Stopped(why)
