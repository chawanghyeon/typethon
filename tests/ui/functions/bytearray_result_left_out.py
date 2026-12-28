class Reader:
    def __init__(self) -> None:
        self.held = bytearray()

    def add(self, part: bytes) -> None:
        self.held.extend(part)


def filled(part):
    held = bytearray()
    held.extend(part)
    return held


def main() -> None:
    reader = Reader()
    reader.add(b"ab")
    print(reader.held, filled(b"cd"))


if __name__ == "__main__":
    main()
