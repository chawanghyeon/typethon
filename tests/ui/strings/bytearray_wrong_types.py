

def main() -> None:
    buf = bytearray(b"abc")
    buf.append("a")
    buf[0] = b"a"
    buf[1:2] = 7
    buf.sort()
    print({buf: 1})
    print(memoryview(buf))
    print("a" in buf)
    print(bytearray("text"))
    print(bytearray([1.5]))
    print(buf + "a", buf < "a")


if __name__ == "__main__":
    main()
