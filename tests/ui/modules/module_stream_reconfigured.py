import sys


def quiet() -> None:
    sys.stdout.reconfigure(line_buffering=True)
