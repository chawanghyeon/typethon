import re

from store import Store, day

TITLE = "views"
WORD = re.compile(r"\w+")


def render(text: str) -> str:
    import datetime as dt

    made = Store(text)
    return f"<{made.name}> {len(WORD.findall(text))} {day() + dt.timedelta(days=1)}"
