import logging
import logging.handlers
import os
import tempfile
from logging.handlers import RotatingFileHandler


def show(path: str) -> None:
    with open(path) as f:
        print(os.path.basename(path), repr(f.read()))


def one_file(folder: str) -> None:
    path = os.path.join(folder, "one.log")
    log = logging.getLogger("one")
    log.setLevel(logging.INFO)
    log.propagate = False
    first = logging.FileHandler(path, mode="w", encoding="utf-8")
    first.setFormatter(logging.Formatter("%(asctime)s %(message)s", datefmt="[day]"))
    log.addHandler(first)
    log.info("caf\u00e9 %d", 1)
    log.debug("hidden")
    log.removeHandler(first)
    first.close()
    second = logging.FileHandler(path)
    log.addHandler(second)
    log.error("appended")
    print(second.baseFilename == path, len(log.handlers))
    log.removeHandler(second)
    second.close()
    show(path)


def stamped(folder: str) -> None:
    path = os.path.join(folder, "stamped.log")
    logging.basicConfig(filename=path, format="%(asctime)s|%(msecs)03d|%(levelname)s", level=logging.INFO)
    logging.info("the time")
    with open(path) as f:
        stamp, millis, level = f.read().rstrip().split("|")
    print(len(stamp), stamp[4], stamp[10], stamp[19], stamp[20:] == millis, level)
    logging.basicConfig(force=True, handlers=[logging.NullHandler()])


def rotated(folder: str) -> None:
    path = os.path.join(folder, "turning.log")
    log = logging.getLogger("turning")
    log.setLevel(logging.INFO)
    turning = RotatingFileHandler(path, maxBytes=20, backupCount=2)
    log.addHandler(turning)
    for i in range(7):
        log.info("message %d", i)
    turning.close()
    log.removeHandler(turning)
    for name in sorted(os.listdir(folder)):
        if name.startswith("turning"):
            show(os.path.join(folder, name))
    plain = logging.handlers.RotatingFileHandler(os.path.join(folder, "late.log"), delay=True)
    print(os.path.exists(os.path.join(folder, "late.log")))
    log.addHandler(plain)
    log.info("made late")
    plain.close()
    show(os.path.join(folder, "late.log"))


def missing(folder: str) -> None:
    try:
        logging.FileHandler(os.path.join(folder, "none", "x.log"))
    except FileNotFoundError as e:
        print("no folder", e.errno)


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        one_file(folder)
        stamped(folder)
        rotated(folder)
        missing(folder)
        logging.shutdown()


if __name__ == "__main__":
    main()
