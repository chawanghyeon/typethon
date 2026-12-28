import configparser
import sys


class Sink:
    def __init__(self) -> None:
        self.lines: int = 0

    def write(self, text: str) -> None:
        print("sink", text)


def dump(cfg: Sink) -> None:
    cfg.write("text")


def main() -> None:
    cfg = configparser.ConfigParser()
    cfg.read_string("[a]\nx = 1\n")
    cfg.write(sys.stdout)
    dump(Sink())


if __name__ == "__main__":
    main()
