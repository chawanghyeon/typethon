import sys


def stop(code: int) -> int:
    if code > 1:
        sys.exit(code)
    return code


def guarded(code: int) -> str:
    try:
        done = stop(code)
    except:  # also an exit
        return f"stopped {code}"
    return f"done {done}"


def main() -> None:
    for code in [0, 1, 2, 3]:
        print(guarded(code))


if __name__ == "__main__":
    main()
