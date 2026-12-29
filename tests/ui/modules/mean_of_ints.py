from statistics import fmean, mean, median, stdev


def spread(sizes: dict[str, int]) -> str:
    middle = median(sizes.values())
    return f"{middle:.1f} {mean(n + 1 for n in sizes.values()):.1f}"


def main() -> None:
    sizes = {"a": 3, "b": 1, "c": 2}
    counted = {1, 2, 6}
    print(spread(sizes), fmean(counted), stdev(sizes.values()))
    print(f"{mean(counted):.2f}")


if __name__ == "__main__":
    main()
