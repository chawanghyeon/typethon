from datetime import datetime, timedelta


def at(day, text):
    hour, minute = text.split(":")
    return day.replace(hour=int(hour), minute=int(minute))


def overlaps(a_start, a_end, b_start, b_end):
    return a_start < b_end and b_start < a_end


class Room:
    def __init__(self, opens, buffer=5):
        self.opens = opens
        self.buffer = buffer

    def fits(self, day, start, end):
        gap = timedelta(minutes=self.buffer)
        return not overlaps(start - gap, end + gap, at(day, "12:00"), at(day, "13:00"))

    def free(self, day, minutes):
        start = at(day, self.opens)
        return self.fits(day, start, start + timedelta(minutes=minutes))


def main():
    room = Room("10:30")
    for minutes in (30, 85, 90):
        print(minutes, room.free(datetime(2024, 5, 6), minutes))


if __name__ == "__main__":
    main()
