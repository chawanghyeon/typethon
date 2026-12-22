import math


def tolerance(rel: float) -> str:
    try:
        return str(math.isclose(1.0, 1.0, rel_tol=rel))
    except ValueError as e:
        return f"ValueError: {e}"


def main() -> None:
    print(math.isnan(math.nan), math.isinf(-math.inf), math.isfinite(1.5), math.isfinite(math.inf), math.isnan(3))
    print(math.isclose(1.0, 1.0000000001), math.isclose(1.0, 1.1), math.isclose(1.0, 1.1, rel_tol=0.2))
    print(math.isclose(0.0, 1e-12), math.isclose(0.0, 1e-12, abs_tol=1e-9), math.isclose(2, 2, rel_tol=0))
    print(math.isclose(math.inf, math.inf), math.isclose(math.inf, -math.inf), math.isclose(math.nan, math.nan))
    print(math.isclose(a=1.0, b=1.05, abs_tol=0.1), math.isclose(1.0, 1.0000001, abs_tol=0.0, rel_tol=1e-6))
    print(tolerance(1e-9), tolerance(-1.0))
    tenths = [0.1] * 10
    print(math.fsum(tenths), sum(tenths, 0.0), math.fsum([1e100, 1.0, -1e100]), math.fsum([1, 2, 3]))
    print(math.fsum([math.inf, 1.0]), math.fsum([1e-16, 1.0, 1e16]), math.fsum([-0.0]), math.fsum([0.1, 0.2, 0.3]))
    nothing: list[float] = []
    none_int: list[int] = []
    print(math.fsum(nothing), math.prod([1, 2, 3, 4]), math.prod([2, 3], start=10), math.prod(none_int))
    print(math.prod([0.5, 4.0, 3.0], start=1.0), math.prod(nothing, start=2.5), math.prod([-3, 5, 7]))
    words = ["a", "b"]
    print(math.prod([len(w) for w in words]), math.fsum([float(len(w)) for w in words]))


if __name__ == "__main__":
    main()
