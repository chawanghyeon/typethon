import logging
import sys

logger = logging.getLogger("app")
other = logging.getLogger("service.worker")


def work(n: int) -> int:
    logger.info("working on %d", n)
    logger.warning("careful: %s", "hot")
    return n * 2


def main() -> None:
    logging.basicConfig(stream=sys.stdout, level=logging.INFO, format="%(levelname)s:%(name)s:%(message)s")
    print(work(2))
    logger.debug("hidden")
    logger.error("failed %d of %d", 1, 3)
    other.info("from the worker")
    print(logger.isEnabledFor(logging.DEBUG))
    logger.setLevel(logging.DEBUG)
    logger.debug("now shown")
    print(logger.isEnabledFor(logging.DEBUG), other.isEnabledFor(logging.DEBUG))
    logging.critical("root %s", "message")
    logging.getLogger().warning("through the root logger")
    logger.log(logging.ERROR, "level %d", logging.ERROR)
    logging.getLogger("service").setLevel("ERROR")
    other.warning("dropped by the parent level")
    other.error("kept by the parent level")


if __name__ == "__main__":
    main()
