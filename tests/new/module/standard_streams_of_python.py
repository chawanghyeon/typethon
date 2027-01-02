import sys


def tell(text: str) -> None:
    print(text, file=sys.stdout)
    sys.stderr.write(text + " err\n")
    sys.stdout.flush()


def guarded(text: str) -> str:
    held = [text]
    try:
        print(text, file=sys.stderr)
    except ValueError as e:
        return f"caught {e}"
    finally:
        held.append("ended")
    return ", ".join(held)


def ask() -> list[str]:
    first = input("? ")
    return [first, sys.stdin.readline(), *[line for line in sys.stdin]]


def many() -> int:
    return len(sys.argv)
