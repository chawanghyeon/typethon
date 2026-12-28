from statistics import pstdev, pvariance, stdev, variance


def spread(data: list[float]) -> str:
    return f"{stdev(data)} {pstdev(data)} {variance(data)} {pvariance(data)}"


def main() -> None:
    for value in [0.1, 0.7, -3.3, 1e16, 1e-9, 0.0]:
        for count in [2, 3, 7, 10, 49]:
            print(value, count, spread([value] * count))
    print(pvariance([0.1]), pstdev([5.3]))
    print(spread([1.0, 2.0, 3.0, 4.0, 5.0]), pstdev([2.0, 4.0, 4.0, 4.0, 5.0, 5.0, 7.0, 9.0]))
    for data in [[1e6, 0.1, 0.2, 0.3], [0.1, 0.2, 0.3, 1e6], [1e8 + 0.1, 1e8 + 0.2, 1e8 + 0.4], [-0.1, 0.1, 0.35]]:
        print(f"{stdev(data):.10g} {pstdev(data):.10g} {variance(data):.10g} {pvariance(data):.10g}")


if __name__ == "__main__":
    main()
