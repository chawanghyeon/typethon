def main() -> None:
    with open("data.bin", "wb") as f:
        f.write("text")
    with open("data.txt") as g:
        data: bytes = g.read()
    with open("data.bin", "rb+") as h:
        print(h.read(), data)
    with open("data.bin", "rbt") as k:
        print(k.read())


if __name__ == "__main__":
    main()
