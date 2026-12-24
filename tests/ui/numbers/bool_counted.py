def main() -> None:
    days = [31, 28, 31]
    leap, wide = True, False
    print(days[1] + (leap and not wide))
    print(leap + 2)
    print(1.5 * leap)
    print(leap + leap)


if __name__ == "__main__":
    main()
