import logging
import re

from pydantic import BaseModel, HttpUrl


class Site(BaseModel):
    url: HttpUrl


def words() -> re.Pattern[str]:
    return re.compile("[a-z]+")


def logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
