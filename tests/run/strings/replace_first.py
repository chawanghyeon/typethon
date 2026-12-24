def main() -> None:
    for most in [-1, 0, 1, 2, 9]:
        print("a-b-c-d".replace("-", "+", most), "aéb".replace("", "·", most), "".replace("", "x", most))
        print(b"a--b--c".replace(b"--", b"", most), "é".encode().replace(b"", b"|", most))
        print("ßßß".replace("ß", "ss", most))
    print("é".encode().replace(b"", b"|"), "aaa".replace("aa", "b", 1), "none".replace("x", "y", 1))


if __name__ == "__main__":
    main()
