import io
import logging
import os
import sys
import tempfile


class Ups(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return super().format(record).upper()


class Kept(logging.Handler):
    def __init__(self) -> None:
        super().__init__()
        self.lines: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        print("kept", self.format(record), record.levelname, record.getMessage())


class Only(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        return "secret" not in record.getMessage()


def quiet(record: logging.LogRecord) -> bool:
    return record.levelno != 20


def main() -> None:
    log = logging.getLogger("a.b")
    log.propagate = False
    buffer = io.StringIO()
    to = logging.StreamHandler(buffer)
    to.setFormatter(logging.Formatter("{levelname:>8}|{message}", style="{"))
    log.addHandler(to)
    log.setLevel(logging.DEBUG)
    log.info("one")
    log.warning("two %s", [1, 2])
    print(buffer.getvalue(), end="")
    to.setFormatter(Ups("$levelname-$message", style="$"))
    log.error("three")
    print(buffer.getvalue(), end="")
    log.addHandler(Kept())
    to.addFilter(Only())
    log.info("a secret")
    log.addFilter(quiet)
    log.info("dropped")
    log.warning("last")
    print(buffer.getvalue(), end="")
    print(len(log.handlers), log.hasHandlers(), log.parent)
    for handler in log.handlers:
        print(handler.level)
    log.handlers.clear()
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "x.log")
        file = logging.FileHandler(path, encoding="utf-8")
        file.setLevel("ERROR")
        file.setFormatter(logging.Formatter("%(name)s %(user)s %(message)s"))
        log.addHandler(file)
        log.warning("not here", extra={"user": "kim"})
        log.error("여기 %d%%", 5, extra={"user": "kim"})
        log.removeHandler(file)
        file.close()
        with open(path, encoding="utf-8") as f:
            print(f.read(), end="")
    logging.disable(logging.CRITICAL)
    print(log.isEnabledFor(50))
    try:
        logging.Formatter("%(x")
    except ValueError as e:
        print(e)
    try:
        log.setLevel("LOUD")
    except ValueError as e:
        print(e)


if __name__ == "__main__":
    main()
