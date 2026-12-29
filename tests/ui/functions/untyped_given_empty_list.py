import json


def percentile(values, q):
    if not values:
        return None
    ordered = sorted(values)
    lo = int((len(ordered) - 1) * q)
    return ordered[lo]


def names(rows, seen):
    return [r for r in rows if r not in seen]


def main():
    print(percentile([], 0.5), percentile([3, 1, 2], 0.5))
    print(names(["a", "b"], []), names(["a"], ["a"]))
    print(json.dumps({"a": 1}))


if __name__ == "__main__":
    main()
