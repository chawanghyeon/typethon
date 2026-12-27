import locale
import time

form = "%d"


def shape(form: str) -> str:
    return form.upper()


def main() -> None:
    locale.setlocale(locale.LC_ALL, "")
    print(time.strftime(form, time.gmtime(0)), shape("round"))


if __name__ == "__main__":
    main()
