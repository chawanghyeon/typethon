import contextlib
from contextlib import AbstractAsyncContextManager


class Held(contextlib.AbstractContextManager):
    def __enter__(self) -> "Held":
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        print("done")


def lock() -> AbstractAsyncContextManager[None]:
    raise NotImplementedError


def main() -> None:
    print(1)


if __name__ == "__main__":
    main()
