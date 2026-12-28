class Layouts(OSError, ImportError):
    pass


class Order(ValueError, UnicodeError):
    pass


class Unquoted(OSError, KeyError):
    pass


class Coded(Exception):
    def __init__(self, code: int) -> None:
        super().__init__(f"code {code}")
        self.code: int = code


class Named(Exception):
    def __init__(self, name: str) -> None:
        super().__init__(name)
        self.name: str = name


class Later(ValueError, Coded):
    pass


class Two(Coded, Named):
    pass


class Keyed(Named, KeyError):
    pass


class Mixin:
    def size(self) -> int:
        return 1


class Mixed(ValueError, Mixin):
    pass


def main() -> None:
    raise Coded(1)


if __name__ == "__main__":
    main()
