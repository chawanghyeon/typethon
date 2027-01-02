import logging
import os
import sys
import tempfile
from logging import handlers

log = logging.getLogger("shop.cart")


class Short(logging.Formatter):
    def formatException(self, ei: BaseException) -> str:
        return "(the exception)"


def main() -> None:
    logging.basicConfig(stream=sys.stdout, level=logging.INFO, format="%(levelname)s %(name)s %(lineno)d %(funcName)s %(filename)s: %(message)s")
    for handler in logging.getLogger().handlers:
        handler.setFormatter(Short("%(levelname)s %(lineno)d %(funcName)s %(filename)s: %(message)s"))
    log.info("start %s %d", "a", 3)
    log.debug("hidden %s", "x")
    log.warning("plain 100%")
    log.error("table %(a)s", {"a": 5})
    try:
        int("x")
    except ValueError as e:
        log.exception("failed: %s", e)
    log.log(logging.ERROR, "level %r", "q")
    log.setLevel("DEBUG")
    log.debug("shown %5.2f", 3.14159)
    asked = "nothing"
    print(getattr(logging, asked.upper(), 7), getattr(logging, "error".upper()), __name__)
    with tempfile.TemporaryDirectory() as folder:
        turned = handlers.RotatingFileHandler(os.path.join(folder, "a.log"), maxBytes=20, backupCount=2)
        log.addHandler(turned)
        for n in range(6):
            log.debug("line number %d", n)
        log.removeHandler(turned)
        turned.close()
        print(sorted(os.listdir(folder)))
    print(log, log.level, log.getEffectiveLevel(), log.isEnabledFor(10))
    print(logging.getLevelName(20), logging.getLevelName(25))


if __name__ == "__main__":
    main()
