from enum import IntEnum


class Level(IntEnum):
    LOW = 1
    HIGH = 7


def main() -> None:
    a = Level.HIGH
    xs = [Level.LOW, Level.HIGH]
    print(
        int(Level(7)),
        int(a),
        int(xs[0]),
        float(a),
        abs(a),
        bool(a),
        str(int(a)),
        hex(a),
        chr(a + 60),
        round(a),
        int(Level["LOW"]),
    )
    print(a in (1, 7), a & 3, a / 2, f"{a:03d}", divmod(a, 2), bin(a), pow(a, 2), -a, ~a, +a, -xs[1])


if __name__ == "__main__":
    main()
