from importlib import resources

import app

GREETING = resources.files(app).joinpath("data/greeting.txt")


def greeting() -> str:
    return GREETING.read_text(encoding="utf-8").strip()


def rows() -> list[str]:
    return resources.files(__package__).joinpath("data").joinpath("rows.csv").read_text().splitlines()
