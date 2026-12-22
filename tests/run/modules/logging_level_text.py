import logging
import sys


def configure(name: str) -> None:
    logging.basicConfig(stream=sys.stdout, level=name, format="%(levelname)-8s|%(message)s")


def main() -> None:
    configure("DEBUG")
    configure("LOUD")
    log = logging.getLogger("late")
    try:
        log.setLevel("LOUD")
    except ValueError as e:
        print(e)
    log.setLevel("INFO")
    log.debug("debug %s", "line")
    log.info("100%% sure")
    log.warning("plain 100%")
    log.error("%s and %s", "a", "b")
    log.critical("100%% of %s", "all")


if __name__ == "__main__":
    main()
