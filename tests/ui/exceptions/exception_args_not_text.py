class Refused(Exception):
    def __init__(self, code: int) -> None:
        super().__init__(f"refused {code}")
        self.code: int = code


def opened(path: str) -> str:
    try:
        with open(path) as f:
            return f.read()
    except FileNotFoundError as e:
        return str(e.args)


def main() -> None:
    try:
        raise Refused(1)
    except Refused as err:
        print(opened("x"), len(err.args))


if __name__ == "__main__":
    main()
