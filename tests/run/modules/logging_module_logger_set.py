import logging
import sys

logger = logging.getLogger("app")
other = logging.getLogger("app.sub")


def set_up() -> None:
    handler = logging.StreamHandler(sys.stdout)
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    other.propagate = True


def main() -> None:
    set_up()
    logger.info("one")
    other.info("two")
    print(logger.propagate, other.propagate)


if __name__ == "__main__":
    main()
