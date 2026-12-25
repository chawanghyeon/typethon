def show(times: int) -> None:
    from loud import shout

    for _ in range(times):
        print(shout("a"))


def later(times: int) -> int:
    if times > 1:
        import math
    return math.floor(2.5)


class Holder:
    import json

    def text(self) -> str:
        return "a"


if __name__ == "__main__":
    show(1)
    print(later(2), Holder().text())
