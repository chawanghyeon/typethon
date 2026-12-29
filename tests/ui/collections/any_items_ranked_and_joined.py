import json


def names(lines: list[str]) -> None:
    found = set()
    seen = set()
    for line in lines:
        row = json.loads(line)
        found.update(row["names"])
        tags = json.loads(line)["tags"]
        seen.update(tags)
    print(sorted(found), len(seen))


def ranked(text: str) -> None:
    counts = json.loads(text)
    for name, n in sorted(counts.items(), key=lambda kv: -kv[1])[:5]:
        print(name, n)
    print(sorted(counts, key=lambda k: (-counts[k], k)))
    print(-counts["a"])


if __name__ == "__main__":
    names(['{"names": ["a", "b"], "tags": ["x"]}'])
    ranked('{"a": 2, "b": 3, "c": 3}')
