from pydantic import BaseModel


class Engine:
    def __init__(self, power: int) -> None:
        self.power: int = power


class Car(BaseModel):
    name: str
    engine: Engine


def main() -> None:
    print(Car(name="a", engine=Engine(1)).name)


if __name__ == "__main__":
    main()
