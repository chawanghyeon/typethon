from collections import OrderedDict


def newest(seen: dict[str, int], count: int) -> list[str]:
    found: list[str] = []
    for name in reversed(seen):
        if len(found) == count:
            break
        if seen[name] < 0:
            continue
        found.append(name)
    return found


def main() -> None:
    ages = {"ann": 3, "bob": -1, "cid": 5, "dee": 7}
    print(list(reversed(ages)), newest(ages, 2))
    del ages["dee"]
    del ages["ann"]
    ages["eve"] = 9
    ages["ann"] = 1
    print(list(reversed(ages)), list(reversed(ages.values())), sum(reversed(ages.values())))
    for name, age in reversed(ages.items()):
        print(name, age)
    for key in reversed(ages.keys()):
        print(key, ages[key])
    empty: dict[int, int] = {}
    print([n for n in reversed(empty)], {k: v for k, v in reversed(ages.items())})
    rows = {(n, "x"): [n] for n in range(12)}
    for n in range(9):
        del rows[(n, "x")]
    print([row[0] for row in reversed(rows.values())])
    order: OrderedDict[str, int] = OrderedDict()
    order["b"] = 2
    order["a"] = 1
    print(list(reversed(order)))


if __name__ == "__main__":
    main()
