import statistics
from statistics import StatisticsError, mean


def main() -> None:
    print(mean([1, 2, 3]), mean([1, 2]), mean([0.1] * 3), statistics.fmean([1, 2, 3]))
    print(statistics.median([3, 1, 2]), statistics.median([4, 1, 2, 3]), statistics.median([0.5, 1.5]))
    print(statistics.median_low([4, 1, 2, 3]), statistics.median_high([4, 1, 2, 3]))
    print(statistics.mode(["a", "b", "b"]), statistics.multimode([1, 1, 2, 2, 3]), statistics.multimode("aab"))
    print(statistics.variance([1, 2, 3]), statistics.variance([1, 2, 3, 4]), statistics.pvariance([1.5, 2.5]))
    print(statistics.stdev([1, 2, 3, 4]), statistics.pstdev([1.5, 2.5, 4.0]))
    print(statistics.quantiles([1, 2, 3, 4, 5]), statistics.quantiles([1.0, 4.0, 9.0], n=3, method="inclusive"))
    print(mean(n * 2 for n in range(4)), statistics.mean([1e308, 1e308]))
    one: list[list[int]] = [[], [1]]
    for data in one:
        try:
            print(statistics.stdev(data))
        except StatisticsError as error:
            print(error)
    average = mean([1, 2, 4])
    print(f"{average:.2f}", average > 2)


if __name__ == "__main__":
    main()
