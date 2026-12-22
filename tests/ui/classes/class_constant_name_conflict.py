from dataclasses import dataclass


@dataclass
class Base:
    size: int
    LIMIT = 5

    def area(self) -> int:
        return self.size


@dataclass
class FieldOverConstant(Base):
    LIMIT: int


@dataclass
class ConstantOverMethod(Base):
    area = 3


def main() -> None:
    print(FieldOverConstant(1, 2), ConstantOverMethod(1))


if __name__ == "__main__":
    main()
