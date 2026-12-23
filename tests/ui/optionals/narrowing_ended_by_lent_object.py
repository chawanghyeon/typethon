from typethon import inout
from dataclasses import dataclass


@dataclass
class User:
    name: str


@dataclass
class State:
    user: User | None


@dataclass
class Holder:
    state: State


def built() -> State:
    made = State(User("other"))
    made.user = None
    return made


def replace(state: inout[State]) -> None:
    state.user = built().user


def main() -> None:
    holder = Holder(State(User("a name long enough to live on the heap")))
    if holder.state.user is not None:
        replace(holder.state)
        print(holder.state.user.name)


if __name__ == "__main__":
    main()
