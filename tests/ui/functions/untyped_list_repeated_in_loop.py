from collections import defaultdict


def read_sales(text):
    daily = defaultdict(dict)
    for line in text.splitlines():
        sku, day, units = line.split(",")
        daily[sku][int(day)] = int(units)
    return daily


def series(by_day, days):
    return [by_day.get(day, 0) for day in range(1, days + 1)]


def simulate(stock, values, lot):
    history = []
    for day, demand in enumerate(values * 2):
        stock += lot - demand
        history.append((day, stock))
    return history


def main():
    daily = read_sales("milk,1,4\nmilk,3,2\nbread,2,5")
    for sku in sorted(daily):
        values = series(daily[sku], 3)
        print(sku, values, simulate(20, values, 2))


if __name__ == "__main__":
    main()
