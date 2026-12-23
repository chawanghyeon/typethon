import signal
from types import FrameType


def stop(number: int, frame: object) -> None:
    print("stopping", number)


def reload(number: int, frame: FrameType | None) -> None:
    print("reloading", number)


def main() -> None:
    signal.signal(signal.SIGTERM, stop)
    old = signal.signal(signal.SIGHUP, reload)
    before = signal.signal(signal.SIGTERM, signal.SIG_IGN)
    signal.alarm(3)
    signal.signal(signal.SIGINT, signal.SIG_IGN)


if __name__ == "__main__":
    main()
