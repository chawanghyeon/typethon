import logging
import os
import sys
import tempfile
from logging import handlers


class Templates(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return f"{record.levelname} {record.msg!r} {record.getMessage()!r}"


def kept(folder: str) -> None:
    path = os.path.join(folder, "kept.log")
    turning = handlers.RotatingFileHandler(path, maxBytes=100)
    log = logging.getLogger("kept")
    log.addHandler(turning)
    log.error("in the file")
    turning.close()
    with open(path) as f:
        print(f.read())


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        kept(folder)
    shown = logging.StreamHandler(sys.stdout)
    shown.setFormatter(Templates())
    log = logging.getLogger("templates")
    log.addHandler(shown)
    log.warning("%d of %d", 1, 2)
    log.error("plain")


if __name__ == "__main__":
    main()
