class RingFull(BufferError):
    def __init__(self, wanted: int) -> None:
        super().__init__(f"{wanted} bytes")
        self.wanted: int = wanted


def main() -> None:
    try:
        raise RingFull(3)
    except BufferError as e:
        print(repr(e))
    try:
        raise BufferError("full")
    except (EOFError, BufferError) as e:
        print(type(e).__name__, e)


if __name__ == "__main__":
    main()
