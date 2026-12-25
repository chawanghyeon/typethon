import locale


def main() -> None:
    print(locale.setlocale(locale.LC_ALL, "C"))
    try:
        locale.setlocale(locale.LC_NUMERIC, "no_SUCH.locale")
    except locale.Error as e:
        print(type(e).__name__, e)
    print(f"{1234567.891:,.2f}", locale.getpreferredencoding(False) != "")


if __name__ == "__main__":
    main()
