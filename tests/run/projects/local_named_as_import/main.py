from other import Box, days, spans


def main() -> None:
    sys = [x for x in range(3)]
    date = sys[1]

    def inner() -> int:
        return len(sys) + date

    for csv in ["a", "b"]:
        print(csv, sys, inner(), [csv for _ in sys])
    print(days(), spans(["a"]), Box([[1, 2], [3]]).widths)


if __name__ == "__main__":
    main()
