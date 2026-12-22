from statistics import StatisticsError, multimode, quantiles


def main() -> None:
    data = [2.5, 3.5, 1.0, 4.0, 4.0, 7.5, 9.0, 0.5]
    print(quantiles(data))
    print(quantiles(data, n=10))
    print(quantiles(data, n=4, method="inclusive"))
    print(quantiles(data, n=1), quantiles([1.0, 2.0], n=3))
    print(multimode([1, 2, 2, 3, 3]), multimode(["b", "a", "b", "a", "c"]), multimode([5]))
    empty: list[int] = []
    print(multimode(empty))
    for attempt in range(3):
        try:
            if attempt == 0:
                print(quantiles([1.0]))
            elif attempt == 1:
                print(quantiles(data, n=0))
            else:
                print(quantiles(data, method="other"))  # type: ignore
        except StatisticsError as e:
            print("StatisticsError", e)
        except ValueError as e:
            print("ValueError", e)


if __name__ == "__main__":
    main()
