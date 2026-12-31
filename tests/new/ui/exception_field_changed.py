class Failed(Exception):
    def __init__(self, parts: list[int]) -> None:
        super().__init__("failed")
        self.parts: list[int] = parts.copy()


def main() -> None:
    try:
        raise Failed([1])
    except Failed as err:
        err.parts.append(2)
        print(err)


if __name__ == "__main__":
    main()
