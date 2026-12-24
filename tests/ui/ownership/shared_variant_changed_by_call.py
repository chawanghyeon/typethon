from dataclasses import dataclass


@dataclass
class Named:
    name: str


@dataclass
class Sized:
    size: int


@dataclass
class State:
    user: Named | None


SHAPE: Named | Sized = Named("ann")
CURRENT: Named | None = Named("bob")
STATE = State(Named("cy"))


def flip() -> None:
    global SHAPE
    SHAPE = Sized(4096)


def logout() -> None:
    global CURRENT
    CURRENT = None


def forget() -> None:
    global STATE
    STATE.user = None


def union() -> None:
    if isinstance(SHAPE, Named):
        flip()
        print(SHAPE.name)


def optional() -> None:
    if CURRENT is not None:
        logout()
        print(CURRENT.name)


def attribute() -> None:
    if STATE.user is not None:
        forget()
        print(STATE.user.name)


def tested_absent() -> None:
    if CURRENT is not None:
        logout()
        if CURRENT is None:
            print(CURRENT.name)


def around_a_loop() -> None:
    if CURRENT is None:
        return
    for _ in range(2):
        print(CURRENT.name)
        logout()


def main() -> None:
    union()
    optional()
    attribute()
    tested_absent()
    around_a_loop()


if __name__ == "__main__":
    main()
