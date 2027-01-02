import sys
import warnings
from collections.abc import Callable, Iterator


class ToolWarning(UserWarning):
    def __init__(self, text: str, size: int = 3) -> None:
        super().__init__(text)
        self.size: int = size


def old(name: str) -> str:
    warnings.warn(f"{name} is old", DeprecationWarning, stacklevel=2)
    return name


def items(n: int) -> Iterator[int]:
    for i in range(n):
        warnings.warn(f"item {i}", stacklevel=1)
        yield i


def apply(f: Callable[[str], str]) -> str:
    return f("applied")


class Box:
    @property
    def size(self) -> int:
        warnings.warn("size is old", FutureWarning, stacklevel=2)
        return 3

    def __len__(self) -> int:
        warnings.warn("len is old", FutureWarning, stacklevel=2)
        return 3


def main() -> None:
    old("a")
    print(apply(old), list(map(old, ["m", "n"])))
    print([old(x) for x in "xy"])
    print(list(items(2)))
    box = Box()
    print(box.size, len(box))
    warnings.warn(ToolWarning("sized", 4))
    warnings.warn("made by class", ToolWarning)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        old("caught")
        warnings.warn(ToolWarning("sized", 4))
        for w in caught:
            if w.category is ToolWarning:
                print("tool", w.category, f"{w.category}", w.category.__name__)
            elif w.category == DeprecationWarning:
                print("old", w.lineno)
            if issubclass(w.category, (UserWarning, FutureWarning)):
                print("user", repr(w.message))
            if isinstance(w.message, ToolWarning):
                print(w.message.size)
        print([w.category.__name__ for w in caught], len(caught))
    with warnings.catch_warnings():
        warnings.simplefilter("error", DeprecationWarning)
        try:
            old("raised")
        except DeprecationWarning as e:
            print("raised", e, e.args)
    print(warnings.formatwarning("text", UserWarning, "nofile.py", 7), end="")
    print(warnings.formatwarning("text", UserWarning, "nofile.py", 7, "x = 1"), end="")
    warnings.warn_explicit("explicit", UserWarning, "nofile.py", 7)
    warnings.warn_explicit("explicit", UserWarning, "nofile.py", 7)
    warnings.filterwarnings("ignore", "a.*b")
    warnings.warn("A to b")
    warnings.warn("other\nlines")
    print("end", file=sys.stderr)


if __name__ == "__main__":
    main()
