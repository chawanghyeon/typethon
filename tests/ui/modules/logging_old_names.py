import logging
import logging.handlers

log = logging.getLogger("a")


def main() -> None:
    log.warn("careful")
    log.addHandler(logging.handlers.TimedRotatingFileHandler("a.log"))


if __name__ == "__main__":
    main()
