import os

LIMIT = int(os.environ.get("LATE_TOOLS_LIMIT", "3"))


def shout(text: str) -> str:
    return text.upper()[:LIMIT]


def whisper(text: str) -> str:
    return text.lower()[:LIMIT]
