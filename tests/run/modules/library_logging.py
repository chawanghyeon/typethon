import logging
import sys


class Service:
    def __init__(self, log: logging.Logger, limit: int) -> None:
        self.log: logging.Logger = log
        self.limit: int = limit

    def run(self, amount: int) -> None:
        self.log.info("running %d of %d", amount, self.limit)
        if amount > self.limit:
            self.log.warning("over by %.1f%%", (amount - self.limit) * 100 / self.limit)


class Shouting(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return f"<{super().format(record).upper()}|{record.levelno}|{record.getMessage()}>"


logger = logging.getLogger("service")
quiet = logging.getLogger("app.db.quiet")


def tell(log: logging.Logger, text: str) -> None:
    log.info(text)
    log.log(logging.ERROR, "%s again, %r", text, text)


def above(log: logging.Logger) -> str:
    parent = log.parent
    return "nothing" if parent is None else parent.name


def tree() -> None:
    root = logging.getLogger()
    app = logging.getLogger("app")
    db = app.getChild("db")
    print(root, app, db, quiet, sep="\n")
    print(above(quiet), above(db), above(app), above(root))
    print(root.name, db.name, root.getChild("app") == app, logging.getLogger("root") == root)
    app.setLevel(logging.DEBUG)
    print(app.level, db.level, db.getEffectiveLevel(), db.isEnabledFor(10), root.isEnabledFor(20))
    print(app.hasHandlers(), len(app.handlers))


def handlers() -> None:
    app = logging.getLogger("app")
    db = logging.getLogger("app.db")
    plain = logging.StreamHandler(sys.stdout)
    plain.setFormatter(logging.Formatter("%(name)-8s|%(levelname)8s|%(levelno)05d|%(message).12s|"))
    loud = logging.StreamHandler(stream=sys.stdout)
    loud.setLevel("WARNING")
    loud.setFormatter(Shouting("{levelname:<10}{name}: {message}", style="{"))
    loud.set_name("loud")
    print(plain, loud, loud.name, plain.get_name(), logging.NullHandler())
    app.addHandler(plain)
    app.addHandler(plain)
    db.addHandler(loud)
    print(len(app.handlers), plain in app.handlers, loud in app.handlers)
    db.info("a long message is cut")
    db.warning("disk %s", "full")
    db.propagate = False
    db.error("only loud")
    db.propagate = True
    db.disabled = True
    db.error("nothing")
    db.disabled = False
    app.removeHandler(plain)
    print(app.handlers, db.handlers)
    app.addHandler(plain)
    for held in db.handlers:
        held.setFormatter(None)
    db.critical("bare")
    db.removeHandler(loud)


def basic() -> None:
    logging.basicConfig(stream=sys.stdout, level=logging.INFO)
    logging.info("first %s", [1, 2])
    logging.debug("hidden")
    logging.basicConfig(format="%(message)s")
    logger.warning("still %(what)s", {"what": "the first format"})
    logging.basicConfig(force=True, stream=sys.stdout, format="$levelname-${name}$$ $message", style="$")
    logging.log(35, "between")
    tell(logger, "told")
    Service(logger, 10).run(15)
    logger.info(12)
    logger.info("100%")
    logger.info("%d and %5.2f", 3.9, 2.5)
    again = logging.StreamHandler(sys.stdout)
    logging.basicConfig(force=True, handlers=[again], level="WARNING", style="{")
    logger.info("hidden")
    logger.warning("handlers")


def levels() -> None:
    print(logging.getLevelName(20), logging.getLevelName(25), logging.getLevelNamesMapping()["WARN"])
    logging.addLevelName(25, "NOTICE")
    logging.getLogger().setLevel("NOTICE")
    logger.log(25, "a level of its own")
    logging.disable(logging.ERROR)
    logger.error("disabled")
    logger.critical("not disabled")
    logging.disable(logging.NOTSET)
    print(logging.getLevelName(25), logging.DEBUG, logging.FATAL, logging.NOTSET)


def bad_format(fmt: str, style: str) -> None:
    try:
        logging.Formatter(fmt, None, style)  # type: ignore
        print("accepted")
    except ValueError as e:
        print(e)


def errors() -> None:
    for fmt, style in [("plain", "%"), ("%(message)s", "x"), ("none", "{"), ("{message!x}", "{"), ("$", "$")]:
        bad_format(fmt, style)
    bad_format("${message} $", "$")
    bad_format("{message:>20}", "{")
    try:
        logger.setLevel("LOUD")
    except ValueError as e:
        print(e)
    try:
        logging.basicConfig(force=True, stream=sys.stdout, handlers=[logging.NullHandler()])  # type: ignore
    except ValueError as e:
        print(e)


def main() -> None:
    tree()
    handlers()
    basic()
    levels()
    errors()


if __name__ == "__main__":
    main()
