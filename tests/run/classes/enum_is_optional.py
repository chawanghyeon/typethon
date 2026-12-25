from enum import Enum


class State(Enum):
    IDLE = "idle"
    BUSY = "busy"


def changed(old: State | None, new: State | None) -> bool:
    return old is not new


def is_busy(state: State | None) -> bool:
    return state is State.BUSY


def main() -> None:
    print(changed(None, State.IDLE), changed(State.IDLE, State.IDLE), changed(None, None))
    print(is_busy(None), is_busy(State.IDLE), is_busy(State.BUSY))


if __name__ == "__main__":
    main()
