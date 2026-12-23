class Bad(Exception):
    def __init__(self, code: int, detail: str) -> None:
        self.code: int = code
        self.detail: str = detail


class Other(Exception):
    pass


def parse(n: int) -> int:
    if n < 0:
        raise Other("neg")
    return n


def check(n: int) -> str:
    failure = Bad(401, "bad " + str(n))
    try:
        m = parse(n)
        if m > 2:
            raise failure
        word = "ok " + str(m)
    except Other:
        raise failure  # noqa: B904
    return word


def main() -> None:
    for n in (1, 3, -1):
        try:
            print(check(n))
        except Bad as e:
            print("Bad", e.code, e.detail)


if __name__ == "__main__":
    main()
