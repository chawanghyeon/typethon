class Base(Exception):
    def __init__(self, code: int) -> None:
        super().__init__("base")
        self.code: int = code


class Leaf(Base):
    pass


def main() -> None:
    try:
        raise Leaf(1)
    except Base as e:
        if isinstance(e, Leaf):
            print("leaf")
        e = Base(2)
        print(e.code)


if __name__ == "__main__":
    main()
