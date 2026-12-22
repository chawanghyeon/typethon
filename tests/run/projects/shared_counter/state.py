import re

count = 0
PATTERN = re.compile(r"\w+")


def bump(by: int) -> None:
    global count  # noqa: PLW0603
    count += by


def total() -> int:
    return count
