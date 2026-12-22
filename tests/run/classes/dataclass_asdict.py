from dataclasses import asdict, dataclass


@dataclass
class Address:
    city: str
    zip_code: int


@dataclass
class Person:
    name: str
    age: int
    score: float
    active: bool
    address: Address
    tags: list[str]
    extra: dict[str, int]
    stops: list[Address]
    nickname: str | None = None


def main() -> None:
    p = Person("Ann", 30, 1.5, True, Address("Oslo", 123), ["a", "b"], {"k": 1}, [Address("Rome", 7)])
    print(asdict(p))
    data = asdict(p)
    print(data["age"], len(data), data["address"], data["stops"])
    p.address.city = "Bergen"
    print(data["address"], asdict(p)["address"], asdict(Address("x", 1)))


if __name__ == "__main__":
    main()
