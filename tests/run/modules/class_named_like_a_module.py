import datetime
import time
from datetime import date
from datetime import datetime as moment
from datetime import time as clock


def opened(at: clock, day: date) -> moment:
    return moment.combine(day, at)


def main() -> None:
    at: clock = clock(9, 30)
    print(opened(at, date(2024, 1, 2)), clock.min)
    print(time.gmtime(0).tm_year, time.time() > 0, time.strptime("2024", "%Y").tm_year)
    print(datetime.time(1, 2) < at, clock.fromisoformat("10:20"), datetime.datetime(2024, 1, 1))


if __name__ == "__main__":
    main()
