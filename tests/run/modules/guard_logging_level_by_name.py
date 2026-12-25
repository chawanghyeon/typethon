import logging
import os


def main() -> None:
    level = os.environ.get("NO_SUCH_LEVEL", "warning").upper()
    logging.basicConfig(level=getattr(logging, level, logging.INFO), format="%(levelname)s %(message)s")
    logging.warning("shown")
    logging.info("not shown")
    print(logging.getLogger().level, logging.ERROR, getattr(logging, "nothing", 7))
    try:
        print(getattr(logging, level + "x"))
    except AttributeError as e:
        print(e)


if __name__ == "__main__":
    main()
