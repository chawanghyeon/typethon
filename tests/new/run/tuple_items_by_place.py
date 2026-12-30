DAYS = ("mon", "tue", "wed")

def main() -> None:
    n = 4
    print(DAYS[n % 3], DAYS[-n + 2], (1, 2, 3)[n - 2])
    word = "tue"
    print(word in DAYS, word not in ("a", "b"), n in (1, 4), (1, 2) in ((1, 2), (3, 4)), n in ())
    try:
        print(DAYS[n])
    except IndexError as e:
        print(e)

if __name__ == "__main__":
    main()
