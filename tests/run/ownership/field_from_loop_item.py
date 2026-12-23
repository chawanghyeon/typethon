class Entry:
    def __init__(self, title: str, day: str) -> None:
        self.title: str = title
        self.day: str = day


class Group:
    def __init__(self, title: str) -> None:
        self.title: str = title
        self.last: str = ""
        self.days: list[str] = []


def grouped(entries: list[Entry]) -> list[Group]:
    groups: list[Group] = []
    places: dict[str, int] = {}
    for entry in entries:
        if entry.title not in places:
            places[entry.title] = len(groups)
            groups.append(Group(entry.title))
        group = groups[places[entry.title]]
        group.last = entry.day
        group.days.append(entry.day)
    return groups


def main() -> None:
    kept = [entry for entry in [Entry("a", "mon"), Entry("b", "tue"), Entry("a", "wed")] if entry.day != "sun"]
    ordered = sorted(kept, key=lambda e: e.day)
    for group in grouped(ordered):
        print(group.title, group.last, group.days)
    print(len(ordered))


if __name__ == "__main__":
    main()
