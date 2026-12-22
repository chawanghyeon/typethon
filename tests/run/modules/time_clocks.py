import time


def main() -> None:
    start = time.perf_counter()
    time.sleep(0.01)
    time.sleep(0)
    print(time.perf_counter() - start >= 0.01)
    print(time.time() > 1.0e9, time.time_ns() > 1000000000000000000)
    print(time.monotonic() >= 0.0, time.perf_counter_ns() > 0, time.monotonic_ns() > 0)
    print(len(time.strftime("%Y-%m-%d")))
    try:
        time.sleep(-1)
    except ValueError as e:
        print(e)


if __name__ == "__main__":
    main()
