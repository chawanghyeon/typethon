import io
import logging
import sys
from contextlib import redirect_stdout


def main() -> None:
    log = logging.getLogger("job")
    log.setLevel(logging.INFO)
    log.propagate = False
    buf = io.StringIO()
    with redirect_stdout(buf):
        print("before")
        inside = logging.StreamHandler(sys.stdout)
        inside.setFormatter(logging.Formatter("in %(message)s"))
        log.addHandler(inside)
        log.info("one")
        print("after")
    print("captured", repr(buf.getvalue()))
    log.info("two")
    log.removeHandler(inside)
    outside = logging.StreamHandler(sys.stdout)
    outside.setFormatter(logging.Formatter("out %(message)s"))
    log.addHandler(outside)
    with redirect_stdout(io.StringIO()) as held:
        log.info("three")
        print("held")
    print(repr(buf.getvalue()), repr(held.getvalue()))


if __name__ == "__main__":
    main()
