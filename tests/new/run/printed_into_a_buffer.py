import io
import sys
import tempfile
from contextlib import nullcontext, redirect_stderr, redirect_stdout
from pathlib import Path

from typethon import inout


def report(name: str) -> None:
    print("report", name)


def captured(name: str) -> str:
    out = io.StringIO()
    with redirect_stdout(out):
        report(name)
    return out.getvalue()


def nested() -> None:
    outer = io.StringIO()
    inner = io.StringIO()
    with redirect_stdout(outer):
        print("one")
        with redirect_stdout(inner):
            print("two")
            print("seen", outer.getvalue() == "one\n", inner.getvalue() == "two\n")
        print("three")
    print(repr(outer.getvalue()), repr(inner.getvalue()))


def fails(out: inout[io.StringIO]) -> None:
    with redirect_stdout(out):
        print("before")
        raise ValueError("stopped")


def into_a_file(folder: Path) -> None:
    path = folder / "out.txt"
    with open(path, "w") as log, redirect_stdout(log):
        log.write("first\n")
        print("second")
        log.write("third\n")
    print(repr(path.read_text()))


def main() -> None:
    print(repr(captured("a")), repr(captured("b")))
    nested()
    out = io.StringIO()
    try:
        fails(out)
    except ValueError as error:
        print(error, repr(out.getvalue()))
    with tempfile.TemporaryDirectory() as folder:
        into_a_file(Path(folder))
    kept = sys.stdout
    with redirect_stdout(io.StringIO()) as text:
        kept.write("to the terminal\n")
        sys.stdout.write("kept é\n")
        print(text.tell(), file=kept)
    print(repr(text.getvalue()))
    errors = io.StringIO()
    with redirect_stderr(errors):
        print("wrong", file=sys.stderr)
    print(repr(errors.getvalue()))
    names = ["a"]
    with nullcontext(names) as listed:
        listed.append("b")
    print(names)
    shut = io.StringIO()
    try:
        with redirect_stdout(shut):
            shut.close()
            print("lost")
    except ValueError as error:
        print(error)


if __name__ == "__main__":
    main()
