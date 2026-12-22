import logging

logger = logging.getLogger("app")


def dynamic_format(fmt: str) -> None:
    logging.basicConfig(format=fmt)


def unknown_field() -> None:
    logging.basicConfig(format="%(filename)s %(message)s")


def dynamic_message(text: str) -> None:
    logger.info(text, 1)


def too_many() -> None:
    logger.info("one %s", 1, 2)


def keyword() -> None:
    logger.info("kept", extra=1)


def as_value() -> None:
    kept = logger
    print(kept)


def main() -> None:
    dynamic_format("%(message)s")
    unknown_field()
    dynamic_message("a %s")
    too_many()
    keyword()
    as_value()


if __name__ == "__main__":
    main()
