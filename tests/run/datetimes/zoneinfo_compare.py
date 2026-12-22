from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo


@dataclass
class Meeting:
    title: str
    at: datetime
    zone: ZoneInfo

    def local(self) -> datetime:
        return self.at.astimezone(self.zone)


def main() -> None:
    ny = ZoneInfo("America/New_York")
    seoul = ZoneInfo("Asia/Seoul")
    ambiguous = datetime(2024, 11, 3, 1, 30, tzinfo=ny)
    second = ambiguous.replace(fold=1)
    print(ambiguous == second, ambiguous != second, ambiguous < second, ambiguous <= second, second - ambiguous)
    print(
        ambiguous == ambiguous.astimezone(UTC), ambiguous.astimezone(UTC) != ambiguous, second == second.astimezone(UTC)
    )
    print(ambiguous < second.astimezone(UTC), second.astimezone(UTC) > ambiguous, ambiguous - second.astimezone(UTC))
    gap = datetime(2024, 3, 10, 2, 30, tzinfo=ny)
    print(gap == gap.replace(fold=1), gap == gap.astimezone(UTC), gap.astimezone(UTC) - gap.replace(fold=1))
    print(datetime(2024, 6, 1, 9, tzinfo=seoul) == datetime(2024, 6, 1, 0, tzinfo=UTC))
    print(datetime(2024, 6, 1, 9, tzinfo=seoul) < datetime(2024, 6, 1, 0, 30, tzinfo=UTC))
    print(datetime(2024, 6, 1, 9, tzinfo=seoul) > datetime(2024, 6, 1, 0, 30, tzinfo=ny))
    print(datetime(2024, 6, 1, 0, tzinfo=ZoneInfo("UTC")) == datetime(2024, 6, 1, tzinfo=UTC))
    before = datetime(2024, 3, 9, 12, tzinfo=ny)
    after = datetime(2024, 3, 10, 12, tzinfo=ny)
    print(after - before, after.astimezone(UTC) - before.astimezone(UTC), after - before.astimezone(UTC))
    print(
        before + timedelta(days=1), before + timedelta(hours=24), after - timedelta(days=1), timedelta(hours=1) + before
    )
    print(
        datetime(2024, 3, 10, 1, 30, tzinfo=ny) + timedelta(hours=1),
        datetime(2024, 11, 3, 0, 30, tzinfo=ny) + timedelta(hours=1),
    )
    print((after + timedelta(days=240)).tzname(), (after + timedelta(days=240)).fold)
    print(len({after, after.astimezone(UTC), after.astimezone(seoul)}))
    print(len({ambiguous, second, ambiguous.astimezone(UTC)}))
    stamps = [datetime(2024, 3, 10, 2, 30, tzinfo=ny), after, datetime(2024, 3, 10, 3, 30, tzinfo=ny), before]
    print(sorted(stamps), min(stamps[0], stamps[1]), max(stamps[2], stamps[3]))
    mixed = [
        datetime(2024, 6, 1, 9, tzinfo=seoul),
        datetime(2024, 6, 1, 0, 30, tzinfo=UTC),
        datetime(2024, 5, 31, 20, tzinfo=ny),
    ]
    print(sorted(mixed))
    names: dict[str, datetime] = {"seoul": mixed[0], "ny": mixed[2]}
    print(names, names["seoul"] - names["ny"])
    meeting = Meeting("sync", datetime(2024, 3, 10, 12, tzinfo=UTC), seoul)
    print(meeting, meeting.local(), meeting.zone.key, meeting.at == meeting.local())
    meetings = [meeting, Meeting("review", datetime(2024, 11, 3, 5, 30, tzinfo=UTC), ny)]
    for item in meetings:
        print(item.title, item.local(), item.local().fold, item.zone)
    naive = datetime(2024, 3, 10, 12)
    try:
        print(naive < before)
    except TypeError as e:
        print(f"TypeError: {e}")
    try:
        print(before - naive)
    except TypeError as e:
        print(f"TypeError: {e}")
    print(naive == before, before.astimezone(UTC).timestamp() == before.timestamp())


if __name__ == "__main__":
    main()
