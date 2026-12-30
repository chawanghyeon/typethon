import logging
import sys


def quiet(log: logging.Logger) -> None:
    log.propagate = False
    log.disabled = False


class Holder:
    def __init__(self) -> None:
        self.log: logging.Logger = logging.getLogger("h")

    def hush(self) -> None:
        self.log.propagate = False


def main() -> None:
    logging.basicConfig(stream=sys.stdout)
    log = logging.getLogger("x")
    quiet(log)
    Holder().hush()
    print(log.propagate, logging.getLogger("h").propagate)
    logging.getLogger("z").propagate = False


if __name__ == "__main__":
    main()
