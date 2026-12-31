def main() -> None:
    x = 1.0
    seed = 7
    for i in range(400):
        seed = (seed * 1103515245 + 12345) % 2147483648
        x = (seed - 1000000000) / (seed % 97 + 1) * 10.0 ** (seed % 40 - 20)
        print(x, f"{x:.3f}", f"{x:12.1f}|{x:<14.2f}|{x:+.0f}|{seed:>12}|{-seed:<13d}|{seed:x}|{-seed:012d}|{seed:^15}", float(str(x)) == x, int(str(-seed)))
    for i in [0, 7, -7, 123456, -9223372036854775808]:
        print(f"{i:5}|{i:05}|{i:x}|{i:08x}|{i:.2f}|{i:09.1f}|{i:<6}|{i:,}|{i:0}|{i:00}|{i:70}|{i:b}|{i:_}|{i:+}")
    for v in [0.0, -0.0, 2.5, -1e20, float("inf"), float("nan")]:
        print(f"{v:9}|{v:09}|{v:.0f}|{v:070.3f}|{v:.3}|{v:f}|{v:g}|{v:e}|{v:%}|{v:010.2f}|{v:+.1f}")
    for k in range(60, 80):
        print(2.0 ** -k * (2**53 - 1), 2.0**k, 2.0 ** (k - 60) + 0.5, 5e-324, 2.0**-44, 9007199254740993.0 * 2.0 ** (k - 60))
    for v in [0.0, -0.0, 0.1, 1e16, 1e15, 123456789012345680.0, 1e-4, 1e-5, 1.5e300, 0.5, 100.0]:
        print(v, -v, f"{v:.2f}", f"{-v:f}", f"{v:010.3f}", f"{v:*^12.1f}")
    print(int(" 42 "), int("-0"), int("+7"), int("1_000"), float(" 1.5 "), float("1e3"), float("-inf"), float("1_0.5"), float(".5"), float("5."))
    print("12a".isdigit(), "12".isdigit(), "ab1".isalnum(), " \x1c".isspace(), "é".isalpha(), "".isalpha(), "aB".isalpha())


if __name__ == "__main__":
    main()
