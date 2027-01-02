import logging

log = logging.getLogger(__name__)


def work(n: int) -> int:
    log.debug("working on %d", n)
    if n < 0:
        log.warning("%d is %s", n, "negative", extra={"user": "kim"})
    return n * 2


def broken(text: str) -> int:
    try:
        return int(text)
    except ValueError as e:
        log.exception("cannot read %r", text)
        log.error("again", exc_info=e)
        return 0


def asked(name: str) -> tuple[str, int, bool]:
    other = logging.getLogger(name)
    other.setLevel(logging.ERROR)
    other.log(logging.ERROR, "100%")
    logging.info("the root %s", [name])
    return other.name, other.getEffectiveLevel(), other.isEnabledFor(logging.INFO)
