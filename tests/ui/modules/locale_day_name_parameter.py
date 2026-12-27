import locale
import time

form = "%d"


def today(form: str) -> str:
    return time.strftime(form)


def main() -> None:
    locale.setlocale(locale.LC_ALL, "")
    print(time.strftime(form), today("%A"))


if __name__ == "__main__":
    main()
