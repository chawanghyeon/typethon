from datetime import date, datetime, time, timedelta, timezone


def main() -> None:
    letters = "aAbBdHIMSpyYjmfzZFTDRecxXuwUWVGC%"
    moments = [datetime(1000, 1, 1), datetime(2024, 2, 29, 12, 34, 56, 789), datetime(2023, 12, 31, 23, 59, 59, 999999)]
    moments.append(datetime(2026, 1, 1, 0, 5, tzinfo=timezone(timedelta(hours=-3, minutes=-30))))
    moments.append(datetime(2000, 7, 4, 13, tzinfo=timezone(timedelta(hours=9), "50%")))
    for moment in moments:
        print("|".join([moment.strftime("%" + letter) for letter in letters]))
    for day in range(1, 8):
        print(date(2025, day, day).strftime("%a %A %b %B %d/%m/%y 둘째 é %j"))
    print(time(0, 1, 2).strftime("%H:%M:%S %I%p %Y"), repr(datetime(2024, 1, 1).strftime("")), f"{moments[1]:%Y년 %m월}")
    print(moments[1].strftime("100%% %Hh 한글"), moments[1].strftime("%d%%%m"))


if __name__ == "__main__":
    main()
