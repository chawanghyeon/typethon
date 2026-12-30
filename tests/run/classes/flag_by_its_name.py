from enum import Flag, auto


class Fault(Flag):
    NONE = 0
    WEB = auto()
    INK = auto()


def main() -> None:
    f = Fault.NONE
    for name in ["WEB", "INK"]:
        f |= Fault[name]
    print(f, Fault["WEB"])
    try:
        print(Fault["NO"])
    except KeyError as e:
        print("no", e)


if __name__ == "__main__":
    main()
