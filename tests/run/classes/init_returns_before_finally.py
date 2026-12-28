from typing import Self

from typethon import inout


class Session:
    def __init__(self, limit: int) -> None:
        self.state: int = 0
        self.notes: str = "new"
        try:
            if limit > 2:
                return
            self.state = limit
        finally:
            self.state += 100
            self.notes += " checked"
        self.notes += " open"


class Tried:
    def __init__(self, given: list[int]) -> None:
        self.seen: list[int] = []
        for n in given:
            try:
                try:
                    if n > 1:
                        return
                finally:
                    self.seen.append(n)
            finally:
                self.seen.append(-n)
        self.seen.append(0)


class Journal:
    def __init__(self, quick: bool) -> None:
        self.lines: list[str] = []
        self.add("start")
        try:
            if quick:
                return
            self.add("slow")
        finally:
            self.add("finally")
        self.add("end")

    def add(self: inout[Self], line: str) -> None:
        self.lines.append(line)


def main() -> None:
    for limit in (1, 5):
        made = Session(limit)
        print(limit, made.state, made.notes)
    print(Tried([]).seen, Tried([1]).seen, Tried([1, 2, 3]).seen)
    for quick in (True, False):
        print(quick, Journal(quick).lines)


if __name__ == "__main__":
    main()
