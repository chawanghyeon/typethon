import json


def make_orders(n: int, seed: int) -> str:
    cities = ["Seoul", "Paris", "Lima", "Oslo", "Cairo"]
    lines: list[str] = []
    for i in range(n):
        items: list[str] = []
        for _ in range(i % 4 + 2):
            seed = (seed * 1103515245 + 12345) % 2147483648
            price = seed % 90000 / 100
            items.append(f'{{"sku": "p{seed % 500}", "price": {price:.2f}, "count": {seed // 9 % 9 + 1}}}')
        city = cities[seed % len(cities)]
        paid = "true" if seed % 3 > 0 else "false"
        joined = ", ".join(items)
        lines.append(f'{{"id": {i}, "to": {{"city": "{city}", "zip": null}}, "paid": {paid}, "items": [{joined}]}}')
    return "\n".join(lines)


def paid_by_city(text: str) -> dict[str, float]:
    totals: dict[str, float] = {}
    for line in text.split("\n"):
        order = json.loads(line)
        paid: bool = order["paid"]
        if not paid:
            continue
        city: str = order["to"]["city"]
        amount = 0.0
        for item in order["items"]:
            price: float = item["price"]
            count: int = item["count"]
            amount += price * count
        totals[city] = totals.get(city, 0.0) + amount
    return totals


def edges(text: str) -> tuple[int, int]:
    n_items = 0
    letters = 0
    for line in text.split("\n"):
        items = json.loads(line)["items"]
        n_items += len(items)
        first: str = items[0]["sku"]
        last: str = items[-1]["sku"]
        letters += len(first) + len(last)
    return n_items, letters


def main() -> None:
    n_orders = 2000
    text = make_orders(n_orders, 42)
    totals = paid_by_city(text)
    for city in sorted(totals):
        print(city, f"{totals[city]:.2f}")
    n_items, letters = edges(text)
    print(len(text), n_items, letters)


if __name__ == "__main__":
    main()
