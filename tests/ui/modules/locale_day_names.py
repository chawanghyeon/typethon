import locale
import time


def main() -> None:
    locale.setlocale(locale.LC_ALL, "")
    print(time.strftime("%A"))


if __name__ == "__main__":
    main()
