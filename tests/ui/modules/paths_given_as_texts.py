from pathlib import Path


def f(xs: list[str]) -> str:
    return xs[0].upper()


def g(xs: list[Path]) -> str:
    return xs[0].name


def main() -> None:
    ps = [Path("a/b")]
    ss = ["a/b"]
    print(f(ps))
    print(g(ss))
    d: dict[str, int] = {Path("a"): 1}
    print(d["a"])
    t: tuple[str, int] = (Path("q"), 1)
    print(t[0])
    o = {"k": Path("a")}
    e: dict[str, str] = o
    print(e["k"].upper())


if __name__ == "__main__":
    main()
