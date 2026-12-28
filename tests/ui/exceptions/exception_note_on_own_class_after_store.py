class Status(Exception):
    def __init__(self, code: int) -> None:
        super().__init__(f"status {code}")
        self.code: int = code


def main() -> None:
    kept: list[Exception] = []
    try:
        raise Status(1)
    except Status as e:
        kept.append(e)
        e.add_note("late")
    print(len(kept))


if __name__ == "__main__":
    main()
