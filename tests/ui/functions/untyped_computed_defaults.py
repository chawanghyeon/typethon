import sys
import time


def report(text: str, out=sys.stdout) -> None:
    out.write(text + "\n")


def logged(text: str, log=print) -> None:
    log(text)


class Client:
    def __init__(self, name: str, sleep=time.sleep) -> None:
        self.name: str = name
        self._sleep = sleep

    def wait(self) -> str:
        self._sleep(0.0)
        return self.name


def main() -> None:
    report("one")
    logged("two")
    print(Client("three").wait())


if __name__ == "__main__":
    main()
