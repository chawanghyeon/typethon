import os.path
import re
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Settings:
    name: str
    size: int = 3
    tags: list[str] = field(default_factory=list)


def doubled(n: int) -> int:
    total = n
    for step in range(2):
        total += step
    return total * 2


NAMES = {"small": "s", "large": "l"}
ALIASES = {short: name for name, short in NAMES.items()}
DEFAULT = Settings("base", size=doubled(4))
HEADERS = "Accept Host".lower().split()
LIMITS = (doubled(1), max(2, 5))
LOG_NAME = os.path.join("logs", Path("app.txt").with_suffix(".log").name)
SLUG = re.compile(r"\s+")
