class ServiceError(Exception):
    def __init__(self, service: str) -> None:
        super().__init__(f"{service} failed")
        self.service: str = service


class Box:
    def __init__(self) -> None:
        self.last: Exception | None = None


def caught(name: str) -> Exception | None:
    if not name:
        return None
    try:
        raise ServiceError(name)
    except ServiceError as e:
        return e


def retried(times: int) -> Exception | None:
    last: Exception | None = None
    for turn in range(times):
        try:
            raise ServiceError(f"s{turn}")
        except ServiceError as e:
            e.add_note(f"turn {turn} of {e.service}")
            last = e
    return last


def main() -> None:
    kept: list[Exception | None] = [None]
    box = Box()
    print(box.last, caught(""), caught("a"), retried(0))
    try:
        raise ServiceError("b")
    except ServiceError as e:
        box.last = e
    try:
        raise ServiceError("c")
    except ServiceError as e:
        kept.append(e)
    print(box.last, kept)
    last = retried(2)
    if last is not None:
        print(last, last.__notes__, isinstance(last, ServiceError))
    made: Exception | None = ServiceError("d") if kept else None
    print(repr(made))


if __name__ == "__main__":
    main()
