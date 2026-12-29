from collections import defaultdict


def main() -> None:
    teams = defaultdict(lambda: defaultdict(int))
    for team, who, n in [("a", "b", 1), ("a", "c", 2)]:
        teams[team][who] += n
    for team in sorted(teams):
        print(team, sorted(teams[team].items(), key=lambda item: -item[1]))
    rows = defaultdict(lambda: defaultdict(list))
    for team, who, n in [("a", "b", 1), ("a", "c", 2)]:
        rows[team][who].append(n)
    print(rows["a"]["b"], len(rows))
    seen = defaultdict(lambda: {})
    seen["a"]["b"] = 1
    print(seen["a"], len(seen))


if __name__ == "__main__":
    main()
