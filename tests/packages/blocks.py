import tinypkg
from tinypkg import guard, vec


class Mine(Exception):
    def __init__(self, n: int) -> None:
        super().__init__(f"mine {n}")
        self.n: int = n


def plain() -> None:
    with guard("a"), guard("b"):
        print("in")
    with guard("c", tinypkg.TinyError):
        tinypkg.fail("own")
    print("went on")
    for i in range(3):
        with guard(f"loop{i}"):
            if i == 1:
                continue
            print("body", i)
            if i == 2:
                break


def gives(x: int) -> int:
    with guard("r"):
        if x == 1:
            raise Mine(x)
        if x == 2:
            tinypkg.fail("index")
        return x + 1


def hidden() -> int:
    with guard("h", tinypkg.TinyError):
        tinypkg.fail("own")
        return 1
    return 2


def lost() -> int:
    with guard("l", tinypkg.TinyError):
        n: int = tinypkg.add(1, 2)
        tinypkg.fail("own")
        return n


def builtin() -> None:
    xs: list[int] = list(tinypkg.squares(4))
    xs.append(1)
    n: int = sum(tinypkg.squares(4))
    print(xs, n, len(vec(1, 2, 3)) + 1, sorted(tinypkg.names("b", "a")), max(vec(3, 9)))
    print(isinstance(vec(1), tinypkg.Vec), isinstance(3, tinypkg.Vec), hasattr(tinypkg, "nope"))
    if any(vec(0, 1)) and len(vec()) == 0:
        print("any")
    d: dict[str, int] = dict(tinypkg.table())
    print(d, next(tinypkg.squares(2)), next(iter(vec(1))), tuple(tinypkg.squares(2)))
    print(", ".join(str(x) for x in xs), abs(vec(-3)[0]), getattr(tinypkg, "NOPE", 3))


def main() -> None:
    plain()
    print(gives(3))
    for i in (1, 2):
        try:
            gives(i)
        except (Mine, IndexError) as e:
            print("got", e)
    print(hidden())
    builtin()
