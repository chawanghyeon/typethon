import logging
import tempfile
from logging.handlers import RotatingFileHandler
from pathlib import Path

SEEN: int = 0


class Numbered(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        global SEEN
        SEEN += 1
        return f"{SEEN} {super().format(record)}"


def written(path: Path, limit: int) -> str:
    log = logging.getLogger("job")
    log.setLevel(logging.INFO)
    log.propagate = False
    handler = RotatingFileHandler(str(path), maxBytes=limit, backupCount=1)
    handler.setFormatter(Numbered("%(levelname)s %(message)s"))
    log.addHandler(handler)
    for name in ("one", "two", "three"):
        log.info(name)
    log.removeHandler(handler)
    handler.close()
    return path.read_text()


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        print(written(Path(folder) / "free.log", 0), end="")
        print(written(Path(folder) / "limited.log", 1000), end="")
        print(written(Path(folder) / "turned.log", 24), end="")
    print(SEEN)


if __name__ == "__main__":
    main()
