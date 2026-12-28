class Fault(Exception):
    def __init__(self, text: str, code: int) -> None:
        super().__init__(text)
        self.code: int = code


class DiskFault(Fault):
    def __init__(self, path: str, full: bool) -> None:
        if full:
            super().__init__(f"{path} is full", 28)
        else:
            super().__init__(f"{path} failed", 5)
        self.path: str = path


class Quiet(Exception):
    def __init__(self, code: int) -> None:
        self.code: int = code


class Loud(Quiet):
    def __init__(self, text: str) -> None:
        if text:
            super().__init__(len(text))
        else:
            super().__init__(-1)


class Bare(Exception):
    pass


class Told(Bare):
    def __init__(self, text: str) -> None:
        if text:
            super().__init__(text)
        else:
            super().__init__("nothing", 0)
        self.text: str = text


def fail(kind: int) -> None:
    if kind < 2:
        raise DiskFault("/a", kind == 0)
    if kind < 4:
        raise Loud("ab" if kind == 2 else "")
    raise Told("x" if kind == 4 else "")


def main() -> None:
    for kind in range(6):
        try:
            fail(kind)
        except DiskFault as e:
            print(e, repr(e), e.code, e.path)
        except Loud as e:
            print(f"[{e}]", repr(e), e.code)
        except Told as e:
            print(e, repr(e), f"[{e.text}]")


if __name__ == "__main__":
    main()
