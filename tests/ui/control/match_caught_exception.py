class Status(Exception):
    def __init__(self, code: int) -> None:
        super().__init__(f"status {code}")
        self.code: int = code


def outcome(n: int) -> str:
    try:
        raise Status(n)
    except Exception as e:
        match e:
            case Status(code=c):
                return f"status {c}"
            case _:
                return f"other {e}"


def main() -> None:
    print(outcome(503))


if __name__ == "__main__":
    main()
