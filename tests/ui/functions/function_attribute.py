def warn_once(text: str) -> None:
    if getattr(warn_once, "_shown", False):
        return
    warn_once._shown = True
    print(text)


def counted() -> int:
    if not hasattr(counted, "calls"):
        counted.calls = 0
    return 1


def main() -> None:
    def run(n: int) -> int:
        return n + 1

    run.__name__ = "run_all"
    run.__annotations__["n"] = float
    warn_once("a")
    warn_once("b")
    print(run(counted()))


if __name__ == "__main__":
    main()
