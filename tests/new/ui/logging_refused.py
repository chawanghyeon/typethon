import logging
import traceback

log = logging.getLogger(__name__)


def told(n: int, text: str) -> None:
    log.info("%d items", text)
    log.info("%s and %s", n)
    log.info("%s", n, text)
    log.exception("outside")
    log.error("outside", exc_info=True)
    print(traceback.format_exc())
    logging.LoggerAdapter(log, {})
    traceback.extract_stack()


def main() -> None:
    told(1, "a")


if __name__ == "__main__":
    main()
