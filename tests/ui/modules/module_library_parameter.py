import logging


class Shouting(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return record.getMessage().upper()
