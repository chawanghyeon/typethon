from typing import Self

from pydantic import BaseModel

from typethon import inout


class Part(BaseModel):
    name: str
    size: int | None = None


class Ride(BaseModel):
    rider: str
    minutes: int | None = None
    names: list[str] = []
    part: Part | None = None
    count: int = 0


class Yard:
    def __init__(self) -> None:
        self.rides: list[Ride] = [Ride(rider="a"), Ride(rider="b")]
        self.first: Ride = Ride(rider="c")

    def end(self: inout[Self], rider: str) -> Ride | None:
        for ride in self.rides:
            if ride.rider == rider and ride.minutes is None:
                ride.minutes = len(rider) * 4
                ride.count = abs(ride.minutes) + 1
                ride.count += 2
                self.first.minutes = ride.minutes
                print(self.first.minutes + 1, sorted(ride.model_fields_set), sorted(self.first.model_fields_set))
                return ride.model_copy(deep=True)
        return None


def number(text: str) -> int:
    return int(text)


def main() -> None:
    rides = [Ride(rider="a")]
    for ride in rides:
        ride.minutes = 90
        print(abs(ride.minutes))
    one = Ride(rider="b")
    one.minutes = 4
    print(one.minutes + 1, one.model_dump_json(exclude_unset=True), rides[0].model_fields_set == {"rider", "minutes"})
    one.names = ["a", "b"]
    one.names.append("c")
    one.part = Part(name="p")
    one.part.size = 3
    print(one.part.size + 1, one.model_dump(exclude_unset=True))
    one.minutes = None
    print(one.minutes is None, one.model_dump_json(exclude_unset=True))
    rides[0].count = 5
    print(rides[0].model_dump_json(exclude_unset=True))
    other = Ride(rider="z")
    try:
        other.count = number("x")
    except ValueError:
        print(sorted(other.model_fields_set))
    yard = Yard()
    print(yard.end("a"), yard.end("a"))
    print(yard.first.model_dump_json(exclude_unset=True))


if __name__ == "__main__":
    main()
