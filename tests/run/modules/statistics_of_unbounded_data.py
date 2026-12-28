from statistics import mean, pstdev, pvariance, stdev, variance


def spread(data: list[float]) -> None:
    print(mean(data), variance(data), pvariance(data))
    try:
        print(stdev(data))
    except (AttributeError, ValueError) as e:
        print("stdev:", e)
    try:
        print(pstdev(data))
    except (AttributeError, ValueError) as e:
        print("pstdev:", e)


def main() -> None:
    inf, nan = float("inf"), float("nan")
    spread([1.5, 2.5, inf])
    spread([-inf, 1.0])
    spread([inf, 1.0, -inf])
    spread([1.0, nan])
    spread([1.0, 1.0])
    print(pvariance([inf]), "unbounded" if variance([1.0, inf]) > 1000.0 else "steady")


if __name__ == "__main__":
    main()
