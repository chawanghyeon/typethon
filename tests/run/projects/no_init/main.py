from tools import text
from tools.text import shout as loud


def main() -> None:
    print(text.shout("hi"), loud("yo"))


if __name__ == "__main__":
    main()
