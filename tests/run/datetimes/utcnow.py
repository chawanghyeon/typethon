import datetime as dt
from datetime import datetime


def main() -> None:
    now = datetime.utcnow()  # type: ignore
    print(now.tzinfo, abs((now - datetime.now(dt.UTC).replace(tzinfo=None)).total_seconds()) < 5.0)
    print(datetime.utcfromtimestamp(0), datetime.utcfromtimestamp(1.5).isoformat() + "Z")  # type: ignore
    print(dt.datetime.utcfromtimestamp(-86400.25), len(datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")))  # type: ignore


if __name__ == "__main__":
    main()
