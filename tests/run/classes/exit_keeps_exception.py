from typing import Self

from typethon import inout


class Kept:
    def __init__(self) -> None:
        self.reason: BaseException | None = None
        self.count: int = 0

    def __enter__(self) -> Self:
        return self

    def __exit__(self: inout[Self], kind: object, error: BaseException | None, trace: object) -> bool | None:
        self.reason = error
        if error is None:
            return None
        self.count += 1
        if not isinstance(error, Exception):
            return False
        if self.count > 1:
            raise RuntimeError(f"again: {error}")
        return True


def first(k: inout[Kept]) -> str:
    for i in range(3):
        with k:
            if i == 0:
                raise ValueError("zero")
            return f"at {i}"
    return "never"


def kept() -> None:
    k = Kept()
    print(first(k), k.reason, k.count)
    with k:
        raise SystemExit(3) if k.count > 5 else KeyError("x")


def main() -> None:
    try:
        kept()
    except RuntimeError as e:
        print(e, repr(e.__context__))


if __name__ == "__main__":
    main()
