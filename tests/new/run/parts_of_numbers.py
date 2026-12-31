def main() -> None:
    for n in [0, 1, -1, 255, -256, 9223372036854775807]:
        print(n.bit_length(), n.bit_count(), n.real, n.imag, n.numerator, n.denominator, n.conjugate())
    print((5).as_integer_ratio(), (1.5).is_integer(), (2.0).is_integer(), float("inf").is_integer())
    print((1.5).real, (1.5).imag)


if __name__ == "__main__":
    main()
