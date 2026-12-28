import time
from datetime import datetime


def dated(text: str, form: str) -> None:
    try:
        print(datetime.strptime(text, form))
    except ValueError as e:
        print("ValueError", e)
    except Exception:
        print("another exception")


def timed(text: str, form: str) -> None:
    try:
        print(time.strptime(text, form).tm_mday)
    except ValueError as e:
        print("ValueError", e)
    except Exception:
        print("another exception")


def main() -> None:
    for text, form in [("2024 05", "%Y %m"), ("2024 05", "%Y %q"), ("05 05", "%d %d"), ("5 5", "%d %d %q")]:
        dated(text, form)
    dated("1%%", "%d%%%%")
    timed("05 05", "%d %d")
    timed("12:00:00 5", "%X %H")


if __name__ == "__main__":
    main()
