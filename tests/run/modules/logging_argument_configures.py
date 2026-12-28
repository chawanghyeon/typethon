import logging
import sys


def configured() -> str:
    logging.basicConfig(stream=sys.stdout, level=logging.INFO, format="[%(levelname)s] %(message)s")
    return "now"


def main() -> None:
    logging.warning("started %s", configured())
    logging.info("second")
    logging.log(logging.ERROR, "third")
    print(len(logging.getLogger().handlers))


if __name__ == "__main__":
    main()
