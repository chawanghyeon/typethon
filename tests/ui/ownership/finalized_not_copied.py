from typethon import inout, own


class Guard:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def __del__(self) -> None:
        print("del", self.name)


class Failure(Exception):
    def __init__(self, name: str) -> None:
        super().__init__(name)
        self.name: str = name

    def __del__(self) -> None:
        print("gone", self.name)


class Room:
    def __init__(self) -> None:
        self.guard: Guard = Guard("room")
        self.problem: Failure = Failure("room")


def shut(guard: own[Guard]) -> None:
    print("shut", guard.name)


def rename(guard: inout[Guard], other: Guard) -> None:
    guard.name = other.name


def used_after() -> None:
    guard = Guard("g")
    shut(guard)
    print("still", guard.name)


def out_of_a_field(room: Room) -> None:
    shut(room.guard)


def passed_twice() -> None:
    guard = Guard("g")
    rename(guard, guard)


def raised(room: Room) -> None:
    raise room.problem


def main() -> None:
    room = Room()
    out_of_a_field(room)
    used_after()
    passed_twice()
    raised(room)


if __name__ == "__main__":
    main()
