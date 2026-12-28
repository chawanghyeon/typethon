import copy
import logging
import os
import sys
import tempfile
from logging.handlers import RotatingFileHandler


def files_of(log: logging.Logger) -> list[str]:
    return [os.path.basename(h.baseFilename) for h in log.handlers if isinstance(h, logging.FileHandler)]


def kinds(handler: logging.Handler) -> tuple[bool, bool, bool, bool]:
    return (
        isinstance(handler, logging.StreamHandler),
        isinstance(handler, RotatingFileHandler),
        isinstance(handler, (logging.NullHandler, logging.FileHandler)),
        isinstance(handler, (logging.NullHandler, logging.Handler)),
    )


def day_of(handler: logging.Handler) -> str:
    shape = handler.formatter
    if shape is None:
        return "no formatter"
    return "no date" if shape.datefmt is None else shape.datefmt


def main() -> None:
    log = logging.getLogger("asked")
    log.propagate = False
    log.setLevel(logging.INFO)
    with tempfile.TemporaryDirectory() as folder:
        shown = logging.StreamHandler(sys.stdout)
        shown.setLevel(logging.WARNING)
        shown.setFormatter(logging.Formatter("%(levelname)s %(message)s", datefmt="%H"))
        filed = logging.FileHandler(os.path.join(folder, "a.log"))
        turned = RotatingFileHandler(os.path.join(folder, "b.log"), maxBytes=100, backupCount=1)
        for handler in (shown, filed, turned, logging.NullHandler()):
            print(kinds(handler), handler.level, day_of(handler))
            log.addHandler(handler)
        print(files_of(log))
        filed.setFormatter(copy.deepcopy(shown.formatter))
        print(day_of(filed), shown.formatter is None, turned.formatter is not None)
        log.warning("to both")
        with open(filed.baseFilename) as f:
            print(f.read().strip())
        for handler in list(log.handlers):
            if isinstance(handler, logging.FileHandler) and handler.level < logging.WARNING:
                log.removeHandler(handler)
                handler.close()
        print(files_of(log), len(log.handlers))


if __name__ == "__main__":
    main()
