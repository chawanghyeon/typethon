import logging


class Report:
    def __init__(self) -> None:
        self.logger: logging.Logger = logging.getLogger("report")

    def send(self, level: str, message: str) -> None:
        getattr(self.logger, level.lower())(message)


def main() -> None:
    Report().send("info", "started")


if __name__ == "__main__":
    main()
