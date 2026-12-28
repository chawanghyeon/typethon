import logging


class Kept(logging.Handler):
    def emit(self, record: logging.LogRecord) -> None:
        print(record.getMessage())


def is_file(handler: logging.Handler) -> bool:
    return isinstance(handler, (logging.FileHandler, str))


def main() -> None:
    log = logging.getLogger("a")
    log.addHandler(logging.FileHandler("a.log"))
    try:
        print(1 // len(log.name[1:]))
    except ZeroDivisionError:
        log.exception("failed")
    log.addFilter(None)


if __name__ == "__main__":
    main()
