import signal
import time
from contextlib import suppress


def slept() -> None:
    words = ["not", "reached"]
    signal.raise_signal(signal.SIGINT)
    time.sleep(5)
    print(" ".join(words))


def counted() -> int:
    n = 0
    while True:
        n += 1
        if n == 10:
            signal.raise_signal(signal.SIGINT)


def asked() -> None:
    raise KeyboardInterrupt


def main() -> None:
    try:
        slept()
    except KeyboardInterrupt as err:
        print("interrupted", repr(str(err)))
    try:
        print(counted())
    except (KeyboardInterrupt, ValueError):
        print("stopped")
    finally:
        print("finally")
    try:
        try:
            asked()
        except Exception as err:
            print("not here", err)
    except BaseException as err:
        print(type(err).__name__)
    with suppress(KeyboardInterrupt):
        signal.raise_signal(signal.SIGINT)
    for word in ["a", "b"]:
        try:
            signal.raise_signal(signal.SIGINT)
        except KeyboardInterrupt:
            print(word)
            continue
    print("done")


if __name__ == "__main__":
    main()
