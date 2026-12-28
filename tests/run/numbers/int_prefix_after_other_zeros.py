from uuid import UUID


def read(text: str, base: int) -> None:
    try:
        print(ascii(text), base, int(text, base))
    except ValueError as e:
        print(ascii(text), base, ascii(str(e)))


def main() -> None:
    zero, one, wide = "\u0660", "\u0661", "\uff10"
    for text, base in [
        (zero + "x1f", 16),
        (zero + "b1", 0),
        ("+" + zero + "o17", 8),
        ("-" + wide + "X_ff", 0),
        (zero + one, 0),
        (zero + zero, 0),
        (zero, 0),
        (one + "_" + zero, 0),
        ("0x" + one + zero, 0),
        (zero + "x", 16),
        ("0x1f", 16),
        ("0_x1", 16),
        ("", 16),
        (zero + "_" + one, 10),
    ]:
        read(text, base)
    print(UUID(zero + "x" + "1" * 30))


if __name__ == "__main__":
    main()
