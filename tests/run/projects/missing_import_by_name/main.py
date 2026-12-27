try:
    from math import tau

    from another_engine_nobody_has import start
except ImportError as problem:
    REASON = str(problem)
    tau = 6.0

    def start(n: int) -> int:
        return n + 1


def inner() -> str:
    try:
        from engine_nobody_has.parts import go
    except ModuleNotFoundError as err:
        print("missing:", err)
        return type(err).__name__
    return str(go())


def main() -> None:
    print(start(1), REASON, inner(), tau)


if __name__ == "__main__":
    main()
