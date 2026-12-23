import os
import signal
from signal import SIGINT, raise_signal


def survives(number: int) -> None:
    signal.signal(number, signal.SIG_IGN)
    raise_signal(number)
    os.kill(os.getpid(), number)
    print("ignored", number)


def main() -> None:
    print(signal.SIGINT == 2, signal.SIGTERM + 0, SIGINT < signal.SIGKILL)
    survives(SIGINT)
    survives(signal.SIGTERM)
    signal.signal(signal.SIGTERM, signal.SIG_DFL)
    try:
        signal.signal(1000, signal.SIG_IGN)
    except ValueError as e:
        print(e)
    try:
        signal.signal(signal.SIGKILL, signal.SIG_IGN)
    except OSError as e:
        print(e)
    try:
        os.kill(2**22 + 5, signal.SIGTERM)
    except ProcessLookupError as e:
        print(e)


if __name__ == "__main__":
    main()
