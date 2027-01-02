import locale


def main() -> None:
    print(locale.setlocale(locale.LC_ALL, "C"), locale.setlocale(locale.LC_ALL))
    try:
        locale.setlocale(locale.LC_NUMERIC, "no_SUCH.locale")
    except locale.Error as error:
        print(error)
    print(locale.atof("1.5"), locale.atoi("12"), sorted(["b", "C", "a"], key=locale.strxfrm), locale.strcoll("a", "b") < 0)


if __name__ == "__main__":
    main()
