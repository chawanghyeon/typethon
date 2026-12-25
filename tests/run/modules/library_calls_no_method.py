import logging

from typethon import inout

log = logging.getLogger("bot")

MARKERS = ("ERROR", "CRITICAL")


class Watch:
    def __init__(self) -> None:
        self.found: int = 0

    def setLevel(self: inout["Watch"], line: str) -> None:
        if any(m in line for m in MARKERS):
            self.found += 1

    def getLogger(self) -> int:
        return len(MARKERS)

    def get(self, name: str) -> str:
        return f"{name}{MARKERS[0]}"

    def append(self: inout["Watch"], line: str) -> None:
        self.setLevel(line)


def main() -> None:
    print(log.name)
    watch = Watch()
    watch.append("an ERROR")
    print(watch.found, watch.get("a"), watch.getLogger())


if __name__ == "__main__":
    main()
