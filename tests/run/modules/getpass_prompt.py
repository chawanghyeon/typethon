import getpass
import sys


def ask(user: str) -> str:
    return getpass.getpass(f"Password for {user}: ")


def ask_again() -> str:
    first = getpass.getpass()
    return first if first != "" else getpass.getpass(prompt="Again: ", stream=sys.stderr)


def checked(asks: bool) -> str:
    if asks:
        return ask("ann") + ask_again() + getpass.getpass("Last: ", None)
    raise getpass.GetPassWarning("Can not control echo on the terminal.")


def main() -> None:
    try:
        print(checked(len(sys.argv) > 5))
    except getpass.GetPassWarning as e:
        print(type(e).__name__, e)
    try:
        print(checked(False))
    except UserWarning as e:
        print("a warning:", e)


if __name__ == "__main__":
    main()
