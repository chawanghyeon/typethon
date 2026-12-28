import warnings
from typing import Self


class Noisy:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def __enter__(self) -> Self:
        warnings.warn(f"enter {self.name}", stacklevel=1)
        return self

    def __exit__(self, kind: object, error: object, trace: object) -> None:
        warnings.warn(f"exit {self.name}", stacklevel=1)


def main() -> None:
    with warnings.catch_warnings(record=True, action="ignore") as seen, Noisy("a"):
        warnings.warn("body", stacklevel=1)
    print([str(w.message) for w in seen])
    with warnings.catch_warnings(record=True, action="always") as told, Noisy("b") as first, Noisy("c") as second:
        warnings.warn(f"body {first.name}{second.name}", stacklevel=1)
    print([str(w.message) for w in told])
    with (
        warnings.catch_warnings(record=True, action="always") as outer,
        Noisy("d"),
        warnings.catch_warnings(record=True, action="ignore") as inner,
        Noisy("e"),
    ):
        warnings.warn("body", stacklevel=1)
    print([str(w.message) for w in outer], len(inner))


if __name__ == "__main__":
    main()
