import logging
import os
import sys
import time


def environ() -> None:
    os.environ["HOME"] = "/tmp"


def argv() -> None:
    sys.argv.append("x")


def unknown() -> None:
    print(os.system("ls"))


def logger() -> None:
    log = logging.getLogger("x")
    print(log)


def clock() -> None:
    time.sleep("1")


def module_value() -> None:
    print(os)


def main() -> None:
    environ()
    argv()
    unknown()
    logger()
    clock()
    module_value()


if __name__ == "__main__":
    main()
