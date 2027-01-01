from collections.abc import Callable


class Box:
    def __init__(self, name: str) -> None:
        self.name: str = name


class Hooks:
    def __init__(self) -> None:
        self.all: list[Callable[[int], int]] = []


HOOKS = Hooks()


def show(text: str, depth: int) -> int:
    if depth > 0:
        for hook in HOOKS.all:
            hook(depth - 1)
    print("shown", text)
    return len(text)


def make() -> Callable[[int], int]:
    box = Box("first" * 3)

    def run(depth: int) -> int:
        box.name = "other " + str(depth) * 20
        return show(box.name, depth)

    return run


def main() -> None:
    global HOOKS
    HOOKS.all.append(make())
    print(HOOKS.all[0](2))


if __name__ == "__main__":
    main()
