from datetime import datetime, time, timedelta, timezone

from pydantic import BaseModel


class Stamp(BaseModel):
    at: datetime
    of: time


def main() -> None:
    offsets = [
        timedelta(microseconds=5),
        timedelta(microseconds=-5),
        timedelta(seconds=30),
        timedelta(seconds=-30),
        timedelta(seconds=-59, microseconds=-500000),
        timedelta(seconds=59, microseconds=500000),
        timedelta(hours=-5, seconds=-30),
        timedelta(hours=5, seconds=59, microseconds=999999),
        timedelta(hours=-1, microseconds=1),
    ]
    for offset in offsets:
        zone = timezone(offset)
        stamp = Stamp(at=datetime(2024, 1, 2, 3, 4, 5, tzinfo=zone), of=time(3, 4, 5, 600, tzinfo=zone))
        print(offset, stamp.model_dump_json())


if __name__ == "__main__":
    main()
