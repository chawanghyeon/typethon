import math


def main() -> None:
    print(chr(65), chr(233), chr(0x1F600), ord("A"), ord("é"), ord(chr(0x10FFFF)))
    print(divmod(7, 2), divmod(-7, 2), divmod(7, -2), divmod(7.5, 2.0), divmod(-7.5, 2.0))
    print(round(2.5), round(3.5), round(-2.5), round(2.675, 2), round(0.125, 2), round(len("abcdefg")), round(1.5e10))
    print(round(1234.5678, 1), round(-0.5), round(2.0, 3))
    print(hex(255), hex(-31), bin(5), bin(0), oct(8), oct(-9))
    print(math.floor(2.7), math.floor(-2.1), math.ceil(2.1), math.ceil(-2.7), math.floor(3), math.ceil(-4))
    print(min("b", "a"), max("b", "ab"), min(3, 4), max(2.5, 1.0))


if __name__ == "__main__":
    main()
