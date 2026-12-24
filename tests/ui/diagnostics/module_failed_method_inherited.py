__all__ = ["Base", "Lost", "size"]


class Base:
    def reset(self):
        import linecache


class Child(Base):
    pass


class Lost(Missing):
    def size(self) -> int:
        return 1


def size() -> int:
    return "one"
