from statistics import mean, pstdev, pvariance, stdev, variance


def main() -> None:
    print(mean([1e308, 1e308]), mean([-1.5e308, -1.5e308]), mean([1e300, 2e300]))
    print(mean([1e308, -1e308, 3e-300]), mean([2.5e-310, 7.5e-310]) > 0.0)
    print(f"{stdev([1e200, -1e200]):.10g} {pstdev([1e200, 3e200]):.10g} {pstdev([1.5e308, -1.5e308]):.10g}")
    print(f"{stdev([1e-200, 3e-200]):.10g} {pstdev([1e-170, 3e-170]):.10g} {pstdev([1e100, 3e100]):.10g}")
    print(f"{variance([1e150, 3e150]):.10g} {pvariance([1e-150, 3e-150]):.10g} {pvariance([1e-200, 3e-200])}")
    print(stdev([1.0, 3.0, 5.0]), variance([1.0, 2.0, 3.0, 4.0]), pstdev([0.0, 0.0]), pvariance([4.0]))


if __name__ == "__main__":
    main()
