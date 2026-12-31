class Missing(KeyError):
    def __init__(self, name: str) -> None:
        super().__init__(f"no {name}")
        self.name: str = name


class Plain(KeyError):
    pass


def main() -> None:
    for at in range(4):
        try:
            if at == 0:
                raise Missing("x")
            if at == 1:
                raise Plain("a'b")
            if at == 2:
                raise KeyError(3, "b")
            print({"a": 1}["zz"])
        except KeyError as e:
            print(e, repr(e), str(e))
            if at != 2:
                print(e.args)


if __name__ == "__main__":
    main()
