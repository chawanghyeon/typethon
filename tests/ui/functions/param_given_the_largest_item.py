from datetime import datetime


def judged(value):
    if value > 0:
        return f"gain {value}"
    return f"loss {value}"


def best(samples):
    return judged(max(samples))


def start_of_day(moment):
    return moment.replace(hour=0, minute=0)


def last_day(moments):
    return start_of_day(max(moments))


def main() -> None:
    print(best([0.25, 0.75, -1.5]))
    print(best([-0.5, -2.5]))
    moments = [datetime(2024, 1, 2, 3, 4), datetime(2024, 5, 6, 7, 8)]
    print(last_day(moments))


if __name__ == "__main__":
    main()
