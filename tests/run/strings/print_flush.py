import io
import os
import sys
import tempfile
from dataclasses import dataclass


@dataclass
class Log:
    live: bool
    level: int

    def note(self, text: str) -> None:
        print(f"[{self.level}]", text, sep=" ", flush=self.live)
        print("level", self.level, flush=self.live and self.level > 1)


def say(text: str, *, now: bool = False) -> None:
    print(text, flush=now)
    print(text, end="!\n", flush=not now)


def main() -> None:
    print(flush=True)
    print("plain", 1, 2.5, flush=True)
    print("off", flush=False)
    print("sep", "end", sep="-", end="|\n", flush=True)
    print(*[1, 2, 3], sep=", ", flush=True)
    print("to stdout", file=sys.stdout, flush=True)
    say("hello")
    say("again", now=True)
    Log(True, 2).note("started")
    Log(False, 1).note("stopped")
    for i in range(2):
        if i == 0:
            print("zero", flush=True)
        else:
            print("other", flush=i > 5)
    buffer = io.StringIO()
    print("kept", 3, file=buffer, flush=True)
    print(repr(buffer.getvalue()))
    folder = tempfile.mkdtemp()
    path = os.path.join(folder, "out.txt")
    live = True
    with open(path, "w") as f:
        print("first", file=f, flush=live)
        with open(path) as g:
            print(repr(g.read()))
        print("second", file=f, flush=False)
    with open(path) as g:
        print(repr(g.read()))
    os.remove(path)
    os.rmdir(folder)


if __name__ == "__main__":
    main()
